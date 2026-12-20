"""Explicit local export. No polling, collection access or review synchronization."""
from base64 import b64encode
from contextlib import closing
from hashlib import sha256
from html import escape
import http.client
import io
import itertools
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import wave
import zipfile

from . import saved

FIELDS = {"word": "Word", "lemma": "Base form", "readings": "Readings",
          "meanings": "Definitions", "sentence": "Sentence", "translation": "Translation",
          "notes": "Notes", "word_audio": "Word audio", "audio": "Sentence audio"}
PRESETS = {
    "Context": ("sentence audio", "word readings meanings translation notes word_audio"),
    "Vocabulary": ("word", "readings meanings sentence translation notes word_audio audio"),
    "Definition first": ("meanings", "word readings sentence translation notes word_audio audio"),
    "Listening": ("audio", "word readings meanings sentence translation notes word_audio"),
}
MODEL = "ImmersionCaption 1"
NAMES = ["ExampleID", "Prompt", "Answer"]
CARD = {"name": "Recall", "qfmt": "{{Prompt}}", "afmt": "{{FrontSide}}<hr id=answer>{{Answer}}"}
CSS = """.card{font:20px/1.55 'Segoe UI',sans-serif;text-align:center;padding:18px}
.ic-word{font-size:1.55em;font-weight:bold}.ic-sentence{font-size:1.22em}
.ic-readings,.ic-lemma{opacity:.8}.ic-notes{font-size:.9em;margin-top:1em}
.ic-focus{color:#0875bf}.nightMode .ic-focus,.night_mode .ic-focus{color:#65cdf7}
#answer{border:0;border-top:1px solid #8886;margin:20px auto}"""


def defaults(name="Context"):
    front, back = PRESETS[name]
    return dict(front=front.split(), back=back.split(), highlight=True)


def safe(text):
    # Also neutralize Anki media/LaTeX markers embedded in free-form notes.
    return escape(text).replace("[", "&#91;").replace("\x1f", " ").replace("\n", "<br>")


def render(row, layout, audio="", word_audio=""):
    word = row["word"]
    values = {key: safe(row[key]) for key in FIELDS if key not in ("audio", "word_audio")}
    values.update(audio=audio, word_audio=word_audio)
    if word and layout["highlight"]:
        sentence = row["sentence"]
        pos = row["word_start"]
        if pos is None or not sentence.startswith(word, pos):
            pos = sentence.find(word)
        if pos >= 0:
            values["sentence"] = (safe(sentence[:pos]) + '<b class="ic-focus">' + safe(word)
                                  + '</b>' + safe(sentence[pos+len(word):]))
    def side(keys):
        return "".join(f'<div class="ic-{k}">{values[k]}</div>' for k in keys if values[k])
    return side(layout["front"]), side(layout["back"])


def card_fields(row, layout):
    sounds = []
    markers = {}
    keys = layout["front"] + layout["back"]
    snapshot = (saved.export_audio(row, "audio" in keys, "word_audio" in keys)
                if "entry_uid" in row else None)
    for key, size, reader in (("word_audio", "word_size", saved.word_clip), ("audio", "size", saved.clip)):
        if not row.get(size) or key not in layout["front"] + layout["back"]:
            continue
        pcm = snapshot[key] if snapshot is not None else reader(row["id"])
        if not pcm or len(pcm) != row[size]:
            raise ValueError("Saved audio changed. Reopen Saved and try again.")
        filename = "ic_" + sha256(pcm).hexdigest()[:24] + ".wav"
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(pcm)
        sounds.append((filename, buf.getvalue()))
        markers[key] = f"[sound:{filename}]"
    front, back = render(row, layout, **markers)
    if not front or not back:
        raise ValueError("An empty card side was found. Choose fields with content on both sides.")
    # Existing Anki templates repeat FrontSide on the answer. Hide only our new
    # prompt wrapper there, retaining older notes and their duplicate identifiers.
    front = '<div class="ic-prompt">' + front + '</div>'
    back = '<style>.ic-prompt,#answer{display:none}</style>' + back
    identity = json.dumps([row["language"], row["word"], row["sentence"]], ensure_ascii=False)
    return [sha256(identity.encode()).hexdigest()[:24], front, back], sounds


def package(rows, layout, name, folder):
    import genanki
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    model = genanki.Model(1834200711, MODEL, fields=[dict(name=k) for k in NAMES],
                          templates=[CARD.copy()], css=CSS, sort_field_index=1)
    deck = genanki.Deck(1000000000 + int(sha256(name.encode()).hexdigest()[:7], 16), name)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        db = Path(tmp) / "collection.anki2"
        archive = Path(tmp) / "deck.apkg"
        media = {}
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for row in rows:
                fields, sounds = card_fields(row, layout)
                deck.add_note(genanki.Note(model=model, fields=fields, guid=genanki.guid_for(MODEL, fields[0])))
                for sound in sounds:
                    if sound[0] in media:
                        continue
                    idx = str(len(media))
                    media[sound[0]] = idx
                    z.writestr(idx, sound[1])
            now = time.time()
            with closing(sqlite3.connect(db)) as connection, connection:
                genanki.Package(deck).write_to_db(connection.cursor(), now, itertools.count(int(now * 1000)))
            z.write(db, db.name)
            z.writestr("media", json.dumps({i: f for f, i in media.items()}))
        path = folder / ("ImmersionCaption-" + time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns()%1000000:06}.apkg")
        archive.rename(path)
    return path


def request(action, **params):
    with closing(http.client.HTTPConnection("127.0.0.1", 8765, timeout=8)) as conn:
        conn.request("POST", "/", json.dumps(dict(action=action, version=6, params=params)),
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("AnkiConnect rejected the request. Check its settings.")
        result = json.loads(response.read())
    if not isinstance(result, dict) or "error" not in result or "result" not in result:
        raise ValueError("Unexpected AnkiConnect response.")
    if result["error"]:
        raise ValueError(str(result["error"]))
    return result["result"]


def send(row, layout, name):
    added, skipped, reason = send_many([row], layout, name)
    if not added:
        raise ValueError(reason)


def send_many(rows, layout, name):
    """Validate the deck once. Keep memory bounded to one example and its audio."""
    added = skipped = 0
    reason = ""
    try:
        if request("version") < 6:
            raise ValueError("AnkiConnect version 6 is required.")
        if name not in request("deckNames"):
            raise ValueError("Deck unavailable in the active Anki profile. Choose an existing deck in Cards & deck.")
        if MODEL not in request("modelNames"):
            request("createModel", modelName=MODEL, inOrderFields=NAMES, css=CSS,
                    cardTemplates=[dict(Name=CARD["name"], Front=CARD["qfmt"], Back=CARD["afmt"])])
        if request("modelFieldNames", modelName=MODEL) != NAMES:
            raise ValueError("The Anki note type has incompatible fields.")

        for row in rows:
            try:
                fields, sounds = card_fields(row, layout)
            except ValueError as exc:
                skipped += 1
                reason = str(exc)
                continue
            note = dict(deckName=name, modelName=MODEL, fields=dict(zip(NAMES, fields)),
                        tags=["ImmersionCaption"], options=dict(allowDuplicate=False))
            if not request("canAddNotes", notes=[note])[0]:
                skipped += 1
                reason = "Anki declined a card. It may already be in your collection."
                continue
            for filename, data in sounds:
                request("storeMediaFile", filename=filename, data=b64encode(data).decode("ascii"))
            if not request("addNote", note=note):
                raise ValueError("Anki did not confirm the new card.")
            added += 1
    except (OSError, http.client.HTTPException, ValueError) as exc:
        detail = str(exc) if isinstance(exc, ValueError) else "Check that Anki is open with AnkiConnect enabled."
        raise ValueError(f"{added} sent, {skipped} skipped before stopping. {detail}") from exc
    return added, skipped, reason


def decks():
    try:
        return sorted(request("deckNames"), key=str.casefold)
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError("Open Anki with AnkiConnect enabled, then click Load decks.") from exc


def settings_dir():
    from ..paths import shared_library, data_dir, _roaming_app_data
    return _roaming_app_data() if shared_library() else data_dir()


def write_settings(cfg):
    folder = settings_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False, mode="w", encoding="utf8") as stream:
        tmp = Path(stream.name)
        json.dump(cfg, stream, ensure_ascii=False)
    try:
        tmp.replace(folder / "anki.json")
    finally:
        tmp.unlink(missing_ok=True)


def settings(profile, root):
    """Read the shared deck and templates without loading desktop UI code."""
    fallback = dict(wordAudioVersion=1, deck="ImmersionCaption", folder=str(Path(root)/"ImmersionCaption"),
                    direct=False, preset="Context", templates={k: defaults(k) for k in PRESETS})
    try:
        cfg = json.loads((profile/"anki.json").read_text("utf8"))
        if not isinstance(cfg, dict) or not isinstance(cfg.get("templates"), dict):
            return fallback
        for name in PRESETS:
            template = cfg["templates"].setdefault(name, defaults(name))
            if "wordAudioVersion" not in cfg and "audio" in template["front"] + template["back"]:
                template["back"].append("word_audio")
        cfg["wordAudioVersion"] = 1
        if (cfg["preset"] in PRESETS and isinstance(cfg["direct"], bool)
                and all(isinstance(cfg[k], str) and cfg[k].strip() for k in ("deck", "folder"))
                and all(isinstance(cfg["templates"][name]["highlight"], bool)
                        and all(isinstance(cfg["templates"][name][side], list)
                                and all(k in FIELDS for k in cfg["templates"][name][side])
                                for side in ("front", "back")) for name in PRESETS)):
            return cfg
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return fallback

