"""Saved lifecycle regression tests. No real profile, browser or Anki required."""
import base64
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app.core import saved, anki_export as anki
from app.immersion.contracts import Definition
from browser_overlay import library, saved_translation
from browser_overlay.model import Captions
from browser_overlay.native import save_result


class SavedIdentityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, ALC_DATA_DIR=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.assertEqual(saved.local_data_dir(), self.root)
        self.entry = Definition("駅", (), ("station",), language="ja", lemma="駅", start=0, end=1)
        self.model = Captions([dict(track=0, start=0, end=1000, text="駅です")])
        self.model.definition = lambda *args: self.entry
        self.example = saved.Example("駅です", "ja")
        self.audio = b"AB"*16000

    def row(self):
        return dict(saved.items()[0])

    def start(self, serial):
        return save_result(self.model, 0, 55, dict(save=0, captureId=serial, waiting=True))

    def finish(self, serial, pcm=None):
        encoded = base64.b64encode(self.audio if pcm is None else pcm).decode()
        return save_result(self.model, 0, 55, dict(save=0, captureId=serial, attach=True, pcm=encoded))

    def test_delayed_capture_and_reused_id(self):
        self.start(1)
        old = self.row()
        saved.remove(old["id"], row=old)
        self.start(2)
        new = self.row()
        self.assertEqual(old["id"], new["id"])
        self.assertNotEqual(old["entry_uid"], new["entry_uid"])
        self.finish(1)
        self.assertFalse(self.row()["size"])
        self.finish(2)
        self.assertEqual(saved.clip(new["id"]), self.audio)
        self.assertTrue(self.row()["word_size"])
        self.assertIsNone(self.finish(2)[1])
        self.assertFalse(self.model.pending_audio)

    def test_reverse_completion_duplicate_and_manual_word(self):
        self.start(1)
        self.start(2)
        row = self.row()
        saved.set_word_audio(row, b"XY"*800)
        self.finish(2)
        self.finish(1, b"CD"*16000)
        self.assertEqual(saved.clip(row["id"]), self.audio)
        self.assertEqual(saved.word_clip(row["id"]), b"XY"*800)
        self.assertEqual(len(saved.items()), 1)
        self.assertEqual(self.row()["entry_uid"], row["entry_uid"])

    def test_stale_audio_edit_delete_and_export(self):
        saved.save(self.example, self.entry)
        saved.set_word_audio(self.row(), b"AB"*800)
        row = self.row()
        ref = library.token(row)
        saved.set_word_audio(row, b"CD"*800)
        current = self.row()
        self.assertEqual(current["word_size"], row["word_size"])
        self.assertEqual(current["revision"], row["revision"]+1)
        self.assertNotEqual(library.token(current), ref)
        with self.assertRaises(ValueError):
            saved.set_word_audio(row, b"EF"*800)
        with self.assertRaises(ValueError):
            saved.edit(row, dict(row, notes="obsolete"))
        with self.assertRaises(ValueError):
            saved.remove(row["id"], row=row)
        with self.assertRaises(ValueError):
            anki.card_fields(row, anki.defaults())
        for action in ("send", "package", "edit"):
            with patch.object(anki, "request", side_effect=AssertionError):
                response = library.respond(dict(library=action, refs=[[row["id"], ref]]))
            self.assertEqual(response["stale"], [row["id"]])
        fields, sounds = anki.card_fields(current, anki.defaults())
        self.assertEqual(sounds[0][1][-1600:], b"CD"*800)

    def test_late_translation_is_bound_to_entry(self):
        example = saved.Example("駅です", "ja", "", self.audio)
        saved.save(example, self.entry)
        row = self.row()
        job = saved_translation.pending(row["entry_uid"])
        self.assertTrue(job)
        saved.remove(row["id"], row=row)
        saved.save(example, self.entry)
        self.assertEqual(saved_translation.translate(job), {})
        self.assertFalse(saved.remember_translation(row["id"], self.audio, "old", uid=row["entry_uid"]))
        new = self.row()
        saved.edit(new, dict(new, translation="edited"))
        self.assertFalse(saved.remember_translation(new["id"], self.audio, "auto", uid=new["entry_uid"]))
        self.assertEqual(self.row()["translation"], "edited")

    def test_migration_rollback_and_older_writer(self):
        with closing(sqlite3.connect(self.root/"saved.sqlite3")) as db, db:
            db.execute("""CREATE TABLE examples(id INTEGER PRIMARY KEY,language TEXT,word TEXT,
                lemma TEXT,readings TEXT,meanings TEXT,sentence TEXT,translation TEXT,pcm BLOB,
                created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(language,word,sentence))""")
            db.execute("INSERT INTO examples(sentence,pcm) VALUES('first',?)", (self.audio,))
        migrate = saved._migrate
        def fail(db):
            migrate(db)
            raise sqlite3.OperationalError("simulated interruption")
        with patch.object(saved, "_migrate", fail), self.assertRaises(sqlite3.OperationalError):
            saved.connect()
        with closing(sqlite3.connect(self.root/"saved.sqlite3")) as db:
            self.assertNotIn("entry_uid", [r[1] for r in db.execute("pragma table_info(examples)")])
        row = self.row()
        self.assertEqual(saved.clip(row["id"]), self.audio)
        self.assertEqual(row, self.row())
        with closing(saved.connect()) as db, db:
            db.execute("INSERT INTO examples(sentence) VALUES('second')")
            db.execute("UPDATE examples SET notes='changed' WHERE id=1")
        second, first = saved.items()
        self.assertTrue(second["entry_uid"])
        self.assertNotEqual(first["entry_uid"], second["entry_uid"])
        self.assertEqual(first["revision"], 2)
