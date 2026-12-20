"""Local, user-selected examples. No automatic learning history."""
from contextlib import closing
from dataclasses import dataclass, replace
import sqlite3

from .clip_bounds import extract_clips, speech_regions
from ..paths import study_dir as local_data_dir


@dataclass(frozen=True)
class Example:
    sentence: str
    language: str = ""
    translation: str = ""
    pcm: bytes = b""  # signed 16-bit mono at 16 kHz
    timings: tuple = ()
    origin: float | None = None
    activity: tuple | None = None


def timed_example(example, module=None, words=()):
    """Prefer source timings. Estimate only on save when the source lacks them."""
    if not example.pcm or example.timings:
        return example
    from .subtitle_timing import estimate
    from .word_timing import align
    if module is None:
        from ..immersion.languages import resolve
        module = resolve(example.language, example.sentence)
    duration = len(example.pcm)/32000
    text = example.sentence
    if not words:
        example = replace(example, activity=speech_regions(example.pcm))
        words = estimate(text, example.pcm, duration, module, activity=example.activity)
    timings = align(text, words, 0., duration, module)
    return replace(example, timings=timings, origin=0.)


def word_segment(example, entry):
    return extract_clips(example, entry)[1]


def sentence_segment(example):
    return extract_clips(example)[0]


def connect():
    db = sqlite3.connect(local_data_dir() / "saved.sqlite3", timeout=.25)
    db.row_factory = sqlite3.Row
    try:
        columns = {r["name"] for r in db.execute("PRAGMA table_info(examples)")}
        if not {"entry_uid", "revision"} <= columns:
            with db:
                # Recheck under the write lock if another helper migrated first.
                db.execute("BEGIN IMMEDIATE")
                _migrate(db)
    except Exception:
        db.close()
        raise
    return db


def _migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS examples(
        id INTEGER PRIMARY KEY, language TEXT, word TEXT, lemma TEXT,
        readings TEXT, meanings TEXT, sentence TEXT, translation TEXT, pcm BLOB, word_start INTEGER,
        notes TEXT NOT NULL DEFAULT '', manual_translation INTEGER NOT NULL DEFAULT 0,
        created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(language, word, sentence))""")
    columns = {col["name"] for col in db.execute("PRAGMA table_info(examples)")}
    if "word_start" not in columns:
        db.execute("ALTER TABLE examples ADD COLUMN word_start INTEGER")
    if "notes" not in columns:
        db.execute("ALTER TABLE examples ADD COLUMN notes TEXT NOT NULL DEFAULT ''")
    if "manual_translation" not in columns:
        db.execute("ALTER TABLE examples ADD COLUMN manual_translation INTEGER NOT NULL DEFAULT 0")
    if "word_pcm" not in columns:
        db.execute("ALTER TABLE examples ADD COLUMN word_pcm BLOB")
    if "entry_uid" not in columns:
        db.execute("ALTER TABLE examples ADD COLUMN entry_uid TEXT")
    if "revision" not in columns:
        db.execute("ALTER TABLE examples ADD COLUMN revision INTEGER NOT NULL DEFAULT 1")
    db.execute("UPDATE examples SET entry_uid=lower(hex(randomblob(16))) WHERE entry_uid IS NULL")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS saved_identity ON examples(entry_uid)")
    # Triggers also cover writes from an older desktop process sharing the library.
    db.execute("""CREATE TRIGGER IF NOT EXISTS saved_insert AFTER INSERT ON examples
        WHEN NEW.entry_uid IS NULL BEGIN
        UPDATE examples SET entry_uid=lower(hex(randomblob(16))) WHERE id=NEW.id;
        END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS saved_change AFTER UPDATE OF
        language,word,lemma,readings,meanings,sentence,translation,pcm,word_start,
        notes,manual_translation,word_pcm ON examples BEGIN
        UPDATE examples SET revision=revision+1 WHERE id=NEW.id;
        END""")


def save(example, entry=None, audio=True):
    return save_with_identity(example, entry, audio)[0]


def save_with_identity(example, entry=None, audio=True):
    if not example.sentence.strip():
        raise ValueError("Missing sentence")
    if audio and entry and example.pcm and not example.timings:
        example = timed_example(example)
    sentence, word = extract_clips(example, entry) if audio else (b"", b"")
    start = entry.start if entry and example.sentence[entry.start:entry.end] == entry.word else None
    with closing(connect()) as db, db:
        result = db.execute("""INSERT INTO examples
            (language,word,lemma,readings,meanings,sentence,translation,pcm,word_start,word_pcm)
            VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(language,word,sentence) DO UPDATE SET
            word_pcm=coalesce(examples.word_pcm, excluded.word_pcm),
            word_start=coalesce(examples.word_start, excluded.word_start),
            pcm=CASE WHEN length(examples.pcm)=0 THEN excluded.pcm ELSE examples.pcm END,
            translation=CASE WHEN examples.translation='' AND examples.manual_translation=0 THEN excluded.translation ELSE examples.translation END
            WHERE (examples.word_pcm IS NULL AND excluded.word_pcm IS NOT NULL)
               OR (examples.word_start IS NULL AND excluded.word_start IS NOT NULL)
               OR (length(examples.pcm)=0 AND length(excluded.pcm)>0)
               OR (examples.translation='' AND examples.manual_translation=0 AND excluded.translation!='')""",
            (entry.language if entry else example.language, entry.word if entry else "",
             entry.lemma if entry else "",
             " · ".join(v for _, v in entry.pronunciations) if entry else "",
             "\n".join(entry.meanings) if entry else "", example.sentence, example.translation,
             sentence, start, word or None))
        identity = db.execute("""SELECT entry_uid FROM examples
            WHERE language=? AND word=? AND sentence=?""",
            (entry.language if entry else example.language, entry.word if entry else "",
             example.sentence)).fetchone()
        return bool(result.rowcount), identity[0]


def items():
    with closing(connect()) as db:
        return db.execute("""SELECT id,entry_uid,revision,language,word,lemma,readings,meanings,sentence,
            translation,notes,manual_translation,word_start,coalesce(length(word_pcm),0) AS word_size,length(pcm) AS size,created FROM examples ORDER BY id DESC""").fetchall()


def attach_sentence(language, word, sentence, pcm, word_pcm=b"", *, uid):
    """Complete a pending capture without recreating removed entries or replacing audio."""
    if not pcm or len(pcm) > 640000 or len(pcm) % 2:
        return False
    with closing(connect()) as db, db:
        return bool(db.execute("""UPDATE examples SET
            pcm=CASE WHEN length(pcm)=0 THEN ? ELSE pcm END,
            word_pcm=coalesce(word_pcm, ?)
            WHERE entry_uid=? AND language=? AND word=? AND sentence=?
            AND (length(pcm)=0 OR (word_pcm IS NULL AND ?))""",
            (pcm, word_pcm or None, uid, language, word, sentence, bool(word_pcm))).rowcount)


def set_word_audio(row, pcm):
    if not row["word"] or len(pcm) > 320000 or len(pcm) % 2:
        raise ValueError("Select a word clip up to ten seconds.")
    with closing(connect()) as db, db:
        if not db.execute("UPDATE examples SET word_pcm=? WHERE id=? AND entry_uid=? AND revision=?",
                          (pcm, row["id"], row["entry_uid"], row["revision"])).rowcount:
            raise ValueError("The example has changed. Reopen Saved.")


def export_audio(row, sentence, word):
    """Validate metadata and read just the requested clips in one SQLite snapshot."""
    with closing(connect()) as db:
        result = db.execute("""SELECT CASE WHEN ? THEN pcm END, CASE WHEN ? THEN word_pcm END
            FROM examples WHERE id=? AND entry_uid=? AND revision=?""",
            (sentence, word, row["id"], row["entry_uid"], row["revision"])).fetchone()
        if not result:
            raise ValueError("Saved entry changed. Refresh and review it before exporting.")
        return {"audio": result[0], "word_audio": result[1]}


def word_clip(key):
    with closing(connect()) as db:
        row = db.execute("SELECT word_pcm FROM examples WHERE id=?", (key,)).fetchone()
        return (row[0] or b"") if row else b""


def clip(key):
    with closing(connect()) as db:
        row = db.execute("SELECT pcm FROM examples WHERE id=?", (key,)).fetchone()
        return row[0] if row else b""


def remove(key, *, row=None):
    with closing(connect()) as db, db:
        if row is None:
            db.execute("DELETE FROM examples WHERE id=?", (key,))
        elif not db.execute("DELETE FROM examples WHERE id=? AND entry_uid=? AND revision=?",
                            (key, row["entry_uid"], row["revision"])).rowcount:
            raise ValueError("Example changed. Review the refreshed entry before deleting.")



def remember_translation(key, pcm, text, *, uid=None):
    # A deleted row ID may have been reused while the model was running.
    with closing(connect()) as db, db:
        return bool(db.execute("""UPDATE examples SET translation=?
            WHERE id=? AND entry_uid=? AND pcm=? AND translation='' AND manual_translation=0""", (text, key, uid, pcm)).rowcount)

def edit(row, values):
    """Only change the saved copy. Leave recorded speech and the pack untouched."""
    word = values["word"]
    sentence = values["sentence"]
    if not sentence or (row["word"] and not word):
        raise ValueError("Keep a sentence and a word for vocabulary entries.")
    start = row["word_start"]
    if word and (start is None or not sentence.startswith(word, start)):
        start = sentence.find(word)
        if start < 0:
            start = None
    changed = values["translation"] != row["translation"]
    with closing(connect()) as db, db:
        result = db.execute("""UPDATE examples SET word=:word, lemma=:lemma, readings=:readings,
            meanings=:meanings, sentence=:sentence, notes=:notes, word_start=:start,
            translation=CASE WHEN :changed THEN :translation ELSE translation END,
            manual_translation=CASE WHEN :changed THEN 1 ELSE manual_translation END
            WHERE id=:id AND entry_uid=:uid AND revision=:revision""",
            dict(values, start=start, changed=changed, id=row["id"], uid=row["entry_uid"],
                 revision=row["revision"]))
        if not result.rowcount:
            raise ValueError("This example has changed. Reopen it and try again.")
