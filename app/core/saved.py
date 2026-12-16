"""Local, user-selected examples. No automatic learning history."""
from contextlib import closing
from dataclasses import dataclass
import sqlite3

from ..paths import local_data_dir


@dataclass(frozen=True)
class Example:
    sentence: str
    language: str = ""
    translation: str = ""
    pcm: bytes = b""  # signed 16-bit mono at 16 kHz
    timings: tuple = ()
    origin: float | None = None


def word_segment(example, entry):
    if not entry or not example.pcm or example.origin is None:
        return b""
    hits = [(a, b, i, j) for a, b, i, j in example.timings
            if entry.start <= i < j <= entry.end]
    if not hits or hits[0][2] != entry.start or hits[-1][3] != entry.end:
        return b""
    left = max(0, round((hits[0][0] - example.origin - .035) * 16000))
    right = min(len(example.pcm)//2, round((hits[-1][1] - example.origin + .055) * 16000))
    return example.pcm[2*left:2*right] if 800 <= right-left <= 160000 else b""


def connect():
    db = sqlite3.connect(local_data_dir() / "saved.sqlite3", timeout=.25)
    db.row_factory = sqlite3.Row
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
    return db


def save(example, entry=None, audio=True):
    if not example.sentence.strip():
        raise ValueError("Missing sentence")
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
             example.pcm if audio else b"", start, (word_segment(example, entry) or None) if audio else None))
        return bool(result.rowcount)


def items():
    with closing(connect()) as db:
        return db.execute("""SELECT id,language,word,lemma,readings,meanings,sentence,
            translation,notes,manual_translation,word_start,coalesce(length(word_pcm),0) AS word_size,length(pcm) AS size,created FROM examples ORDER BY id DESC""").fetchall()


def set_word_audio(row, pcm):
    if not row["word"] or len(pcm) > 320000 or len(pcm) % 2:
        raise ValueError("Select a word clip up to ten seconds.")
    with closing(connect()) as db, db:
        if not db.execute("UPDATE examples SET word_pcm=? WHERE id=? AND word=? AND created=?",
                          (pcm, row["id"], row["word"], row["created"])).rowcount:
            raise ValueError("The example has changed. Reopen Saved.")


def word_clip(key):
    with closing(connect()) as db:
        row = db.execute("SELECT word_pcm FROM examples WHERE id=?", (key,)).fetchone()
        return (row[0] or b"") if row else b""


def clip(key):
    with closing(connect()) as db:
        row = db.execute("SELECT pcm FROM examples WHERE id=?", (key,)).fetchone()
        return row[0] if row else b""


def remove(key):
    with closing(connect()) as db, db:
        db.execute("DELETE FROM examples WHERE id=?", (key,))



def remember_translation(key, pcm, text):
    # A deleted row ID may have been reused while the model was running.
    with closing(connect()) as db, db:
        return bool(db.execute("""UPDATE examples SET translation=?
            WHERE id=? AND pcm=? AND translation='' AND manual_translation=0""", (text, key, pcm)).rowcount)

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
            WHERE id=:id AND created=:created AND sentence=:original""",
            dict(values, start=start, changed=changed, id=row["id"], created=row["created"],
                 original=row["sentence"]))
        if not result.rowcount:
            raise ValueError("This example has changed. Reopen it and try again.")
