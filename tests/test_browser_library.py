"""Browser library features use the same files as the desktop, in an isolated profile."""
import base64
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.core import saved, anki_export
from app.core.word_preferences import WordStore
from app.immersion.contracts import Definition
from browser_overlay.library import handle, respond


class LibraryActions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, ALC_DATA_DIR=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.assertEqual(saved.local_data_dir(), self.root)
        self.assertEqual(anki_export.settings_dir(), self.root)

    def test_audio_chunks_and_same_length_replacement(self):
        audio = b"AB"*320000
        saved.save(saved.Example("test", "ja", "example", audio))
        row = handle(dict(library="list"))["rows"][0]
        self.assertNotIn("pcm", row)
        req = dict(library="audio", id=row["id"], uid=row["entry_uid"],
                   revision=row["revision"], kind="sentence")
        first = respond(req)
        second = respond(dict(req, offset=600000))
        self.assertEqual(base64.b64decode(first["pcm"])+base64.b64decode(second["pcm"]),audio)
        self.assertIn("error",respond(dict(req, kind="word")))
        entry = Definition("駅", (), ("station",), language="ja", lemma="駅", start=0, end=1)
        saved.save(saved.Example("駅です","ja"),entry)
        saved.set_word_audio(saved.items()[0],b"AA"*800)
        changed = saved.items()[0]
        req.update(id=changed["id"],uid=changed["entry_uid"],revision=changed["revision"],kind="word")
        self.assertEqual(base64.b64decode(handle(req)["pcm"]),b"AA"*800)
        saved.set_word_audio(changed,b"BB"*800)
        self.assertIn("error",respond(req))

    def test_masks_filter_and_desktop_refresh(self):
        store=WordStore()
        self.addCleanup(store.db.close)
        req=dict(library="preference",language="ja",word="駅",checked=True)
        for flag,expected in [(1,1),(2,3),(4,6)]:
            self.assertEqual(handle(dict(req,flag=flag))["mask"],expected)
            self.assertTrue(store.refresh())
            self.assertEqual(store.words["ja"]["駅"],expected)
        self.assertEqual(handle(dict(library="preferences",filter=1))["total"],0)
        self.assertEqual(handle(dict(library="preferences",query="駅",filter=4))["total"],1)
        handle(dict(req,flag=0,checked=False))
        store.refresh()
        self.assertFalse(store.words)

    def test_template_both_off_and_conflict(self):
        before=handle(dict(library="list"))
        layout=dict(front=["sentence","word_audio"],back=["meanings","word_audio"],highlight=False)
        req=dict(library="template",preset="Context",original=before["templates"]["Context"],
                 deck="Practice",layout=layout)
        for side in ([],["invalid"]):
            self.assertIn("error",respond(dict(req,layout=dict(layout,front=side))))
        handle(req)
        self.assertIn("error",respond(req))
        desktop=anki_export.settings(self.root,self.root)
        self.assertEqual(desktop["templates"]["Context"],layout)
        self.assertEqual(desktop["deck"],"Practice")
        self.assertEqual(desktop["folder"],before["folder"])
        self.assertEqual(desktop["templates"]["Listening"],before["templates"]["Listening"])
    def test_delete_and_trim_with_stale_checks(self):
        pcm = bytes(range(256))*200
        entry = Definition("駅", (), ("station",), language="ja", lemma="駅", start=0, end=1)
        saved.save(saved.Example("駅です","ja"),entry,False)
        row = saved.items()[0]
        saved.attach_sentence("ja","駅","駅です",pcm,uid=row["entry_uid"])
        def refs():
            public=handle(dict(library="list"))["rows"][0]
            return [[public["id"],public["ref"]]]
        old=refs()
        for a,b in [(-1,900),(1000,900),(1,700),(0,len(pcm))]:
            self.assertIn("error",respond(dict(library="trim",refs=old,start=a,end=b)))
        handle(dict(library="trim",refs=old,start=1600,end=9600))
        self.assertEqual(saved.word_clip(row["id"]),pcm[3200:19200])
        self.assertEqual(saved.clip(row["id"]),pcm)
        self.assertIn("stale",respond(dict(library="delete",refs=old)))
        self.assertIn("stale",respond(dict(library="trim",refs=old,start=0,end=800)))
        handle(dict(library="delete",refs=refs()))
        self.assertFalse(saved.items())

    def test_legacy_preferences_merge_only_once(self):
        import json
        from app.core import word_preferences as prefs
        local=self.root/"desktop"
        legacy=self.root/"helper"
        legacy.mkdir()
        (self.root/"config.json").write_text(json.dumps({"Immersion":{"WordExclusions":{"ja":{"a":1,"b":4}}}}))
        store=WordStore(legacy)
        store.update("ja","a",6)
        store.update("ja","c",4)
        store.db.close()
        with patch.object(prefs,"study_dir",return_value=local),patch.object(prefs,"shared_library",return_value=True),patch.object(prefs,"local_data_dir",return_value=legacy),patch.object(prefs,"_roaming_app_data",return_value=self.root):
            extension=WordStore()
            self.assertEqual(extension.words["ja"],{"a":3,"b":4,"c":4})
            desktop=WordStore(local)
            desktop.update("ja","c",0)
            self.assertTrue(extension.refresh())
            self.assertNotIn("c",extension.words["ja"])
            extension.db.close()
            extension=WordStore()
            self.assertNotIn("c",extension.words["ja"])
            extension.update("ja","a",4,5)
            self.assertTrue(desktop.refresh())
            self.assertEqual(desktop.words["ja"]["a"],6)
            extension.db.close()
            desktop.db.close()
