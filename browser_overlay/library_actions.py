"""On-demand actions for the local library tab. No persistent worker."""
import base64
from contextlib import closing

from app.core import anki_export as anki, saved
from app.core.word_preferences import WordStore, PREFER, HIDE, READING


def audio(req):
    # Bound each native messaging response even for a long imported clip.
    column = {"word": "word_pcm", "sentence": "pcm"}[req["kind"]]
    offset = req.get("offset", 0)
    if type(offset) is not int or offset < 0 or offset > 32_000_000:
        raise ValueError("Invalid audio offset.")
    with closing(saved.connect()) as db:
        row = db.execute(f"""SELECT substr({column},?,600000), length({column})
            FROM examples WHERE id=? AND entry_uid=? AND revision=?""",
            (offset+1, req["id"], req["uid"], req["revision"])).fetchone()
    if not row or not row[0]:
        raise ValueError("Recording missing or changed. Refresh Saved.")
    return dict(pcm=base64.b64encode(row[0]).decode("ascii"), size=row[1])


def pack_options():
    from app.immersion.languages import MODULES
    return {lang: dict(name=module.name, prefer=getattr(module,"supports_priority",False),
                  reading=getattr(module,"caption_readings",{}).get("title","Readings")
                  if hasattr(module,"annotated_words") else "")
            for lang,module in MODULES.items() if hasattr(module,"word_key")}


def inline_options(rows):
    store = WordStore()
    with closing(store.db):
        return {row["id"]: store.words.get(row["language"],{}).get(row["lemma"] or row["word"],0)
                for row in rows if row["word"]}


def preferences(req):
    from app.immersion.languages import MODULES, lookup_word
    store = WordStore()
    with closing(store.db):
        code, key = req.get("language"), req.get("word")
        pack = MODULES.get(code)
        if req["library"] == "lookup":
            if not pack or not key:
                return dict(readings=[], meanings=[])
            entry = pack.lookup_key(key) if hasattr(pack,"lookup_key") else lookup_word(pack, key, 0)
            if not entry:
                return dict(readings=[], meanings=[])
            return dict(readings=[v for _, v in entry.pronunciations], meanings=entry.meanings)
        if req["library"] == "preference":
            if not pack or not isinstance(key, str) or not key.strip() or len(key)>256:
                raise ValueError("Choose a word from an installed pack.")
            flag = req["flag"]
            if flag not in (0, HIDE, READING, PREFER) or type(req["checked"]) is not bool:
                raise ValueError("Unknown assistance option.")
            store.update(code, key, flag if req["checked"] else 0,
                         2 if flag==READING else 5 if flag else 7)
            return dict(mask=store.words.get(code, {}).get(key, 0))
        packs = pack_options()
        terms = req.get("query","").casefold().strip()
        flag = int(req.get("filter",0))
        rows = [(lang,word,mask) for lang,items in store.words.items()
                for word,mask in items.items() if (not code or lang==code)
                and (not flag or flag & mask) and terms in word.casefold()]
        rows.sort()
        page = min(max(0,int(req.get("page",0))),max(0,(len(rows)-1)//40))
        return dict(packs=packs, rows=rows[page*40:page*40+40], total=len(rows), page=page,
                    mask=store.words.get(code, {}).get(key, 0))


def save_template(req, cfg):
    name, layout = req["preset"], req["layout"]
    if name not in anki.PRESETS or type(layout["highlight"]) is not bool:
        raise ValueError("Invalid card template.")
    if req["original"] != cfg["templates"][name]:
        raise ValueError("This template changed elsewhere. Refresh and review it first.")
    clean = dict(highlight=layout["highlight"])
    for side in ("front","back"):
        keys = layout[side]
        if not isinstance(keys,list) or not keys or any(k not in anki.FIELDS for k in keys):
            raise ValueError("Choose at least one field on each side.")
        clean[side] = list(dict.fromkeys(keys))
    deck = req["deck"].strip()
    if not deck or len(deck)>255:
        raise ValueError("Enter a deck name.")
    cfg["templates"][name] = clean
    cfg.update(preset=name,deck=deck)
    anki.write_settings(cfg)
    return dict(message="Template and deck saved for desktop and browser.", layout=clean)
