import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from app.core import anki_export as a


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(id=2, language="ja", word="気", lemma="気", readings="き",
                        meanings="mind", sentence="気と気", translation="mind", notes="<x>[sound:x]",
                        word_start=2, size=0)

    def test_format(self):
        front, back = a.render(self.row, a.defaults())
        self.assertIn('気と<b class="ic-focus">気</b>', front)
        self.assertIn('&lt;x&gt;&#91;sound:x]', back)
        with self.assertRaises(ValueError):
            a.card_fields(self.row, a.defaults("Listening"))

    def test_export(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(a.saved, "clip", return_value=bytes(16)):
            row = dict(self.row, size=16)
            path = a.package([row, dict(row, word="")], a.defaults(), "Test", folder)
            with ZipFile(path) as z:
                self.assertEqual(len(json.loads(z.read("media"))), 1)
                self.assertTrue(z.read("0").startswith(b"RIFF"))
                db = sqlite3.connect(":memory:")
                db.deserialize(z.read("collection.anki2"))
                self.assertEqual(db.execute("select count(*) from cards").fetchone()[0], 2)
                db.close()
            self.assertEqual(list(Path(folder).iterdir()), [path])

    def test_direct(self):
        calls = []
        def reply(action, **args):
            calls.append(action)
            return dict(version=6, deckNames=["Test"], modelNames=[], modelFieldNames=a.NAMES, canAddNotes=[True],
                        addNote=123).get(action)
        with patch.object(a, "request", reply), patch.object(a.saved, "clip", return_value=bytes(16)):
            a.send(dict(self.row, size=16), a.defaults(), "Test")
        self.assertEqual(calls[-2:], ["storeMediaFile", "addNote"])
        with patch.object(a, "request", side_effect=[6, ["Test"], [a.MODEL], a.NAMES, [False]]) as rpc:
            with self.assertRaises(ValueError):
                a.send(self.row, a.defaults(), "Test")
            self.assertEqual(rpc.call_count, 5)


    def test_both_clips(self):
        with patch.object(a.saved,"word_clip",return_value=bytes(6400)), patch.object(a.saved,"clip",return_value=bytes(32000)):
            fields,sounds=a.card_fields(dict(self.row,word_size=6400,size=32000),a.defaults("Definition first"))
            self.assertEqual(len(sounds),2)
            self.assertNotEqual(sounds[0][0],sounds[1][0])
            self.assertIn("mind",fields[1])
            self.assertEqual(fields[2].count("[sound:"),2)

    def test_missing_deck(self):
        with patch.object(a,"request",side_effect=[6,["Other"]]) as rpc:
            with self.assertRaisesRegex(ValueError,"Deck unavailable"):
                a.send(self.row,a.defaults(),"Missing")
            self.assertEqual(rpc.call_count,2)

    def test_mixed_selection(self):
        layout=a.defaults("Definition first")
        layout["front"].extend(["word","word_audio"])
        rows=[dict(self.row,word=w,sentence=w+"です",word_start=0,word_size=3200) for w in ["駅","猫","気"]]
        results=[6,["Trial"],[a.MODEL],a.NAMES,[False],[True],"ok",123,[True],"ok",124]
        with patch.object(a,"request",side_effect=results) as rpc, patch.object(a.saved,"word_clip",return_value=bytes(3200)):
            self.assertEqual(a.send_many(rows,layout,"Trial")[:2],(2,1))
        notes=[call.kwargs["note"] for call in rpc.call_args_list if call.args[0]=="addNote"]
        self.assertEqual(len(notes),2)
        for note in notes:
            self.assertEqual(note["deckName"],"Trial")
            for side in ["Prompt","Answer"]:
                self.assertIn("ic-word",note["fields"][side])
                self.assertEqual(note["fields"][side].count("[sound:"),1)
