import sys
import os
import tempfile
import subprocess
import unittest
from pathlib import Path

from app.updates import update_due, parse_release


class FirstLaunchTests(unittest.TestCase):
    def test_version_source(self):
        release = parse_release({"tag_name":"v0.9.3", "html_url":"https://example.org/"})
        self.assertEqual(release.url, "https://github.com/255pesmat-creator/ImmersionCaption/releases/tag/v0.9.3")
        self.assertIsNone(parse_release({"draft":True}))
        with self.assertRaises(ValueError):
            parse_release({"tag_name":"../x"})

    def test_update_preference(self):
        self.assertFalse(update_due(False, "", "today"))
        self.assertFalse(update_due(True, "today", "today"))
        self.assertTrue(update_due(True, "yesterday", "today"))

    def test_welcome(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([sys.executable, "-c", SCENARIO], check=True, timeout=45,
                           cwd=Path(__file__).resolve().parents[1],
                           env=dict(os.environ, ALC_DATA_DIR=folder, QT_QPA_PLATFORM="offscreen"))


SCENARIO = """
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
app=QApplication([])
from app.ui.welcome import Welcome
from app.config import cfg
from app.immersion.pack_store import CATALOG
w=Welcome()
assert not w.updates.isChecked() and not w.mode.currentIndex()
assert w.selected()==[r for r in CATALOG if r.component != "recordings"]
w.voice.click()
assert w.selected()==[CATALOG[0]]
with patch("app.audio.monitor.available_outputs",return_value=[]):
    w.mode.setCurrentIndex(1)
    assert not w.next.isEnabled()
w.mode.setCurrentIndex(0)
with patch("app.audio.monitor.available_outputs",return_value=["Headphones"]):
    w.mode.setCurrentIndex(1)
    assert w.next.isEnabled()
w.updates.click()
w.language.setCurrentIndex(w.language.count()-1)
assert not w.selected()
w.next.click()
assert w.pages.currentIndex()==1
assert all(w.boxes[k].isChecked() for k in ("whisper-base","whisper-large-v3"))
assert not w.boxes["summary"].isChecked()
w.back.click()
assert w.pages.currentIndex()==0
w.next.click()
for box in w.boxes.values():
    box.setChecked(False)
w.next.click()
assert cfg.get(cfg.language)=="auto" and cfg.get(cfg.synchronized)
assert cfg.get(cfg.outputName)=="Headphones" and not cfg.get(cfg.autoRoute)
assert cfg.get(cfg.welcomeDone) and cfg.get(cfg.updateChecks)
assert cfg.get(cfg.setupDone)
"""

SCENARIO += """
from app import components as c
from PySide6.QtTest import QTest
from types import SimpleNamespace
import sys
assert "app.immersion.languages" not in sys.modules
done=set()
calls=[]
def download(info, progress, stop):
    calls.append(info.id)
    progress(SimpleNamespace(done=1,total=2))
    if info.id==c.LARGE and calls.count(c.LARGE)==1:
        raise OSError("offline")
    done.add(info.id)
def summary(progress, cancelled):
    done.add("summary")
def wait():
    for _ in range(300):
        QTest.qWait(10)
        if not w.stop:
            return
    raise AssertionError("setup did not complete")
cfg.set(cfg.setupDone,False)
cfg.set(cfg.welcomeDone,False)
with patch.object(c,"nvidia_gpu",return_value=None), patch.object(c,"download_model",download), patch.object(c,"is_downloaded",lambda info:info.id in done), patch.object(c.summary,"installed",lambda:"summary" in done), patch.object(c.summary,"install",summary):
    w=Welcome()
    w.language.setCurrentIndex(w.language.count()-1)
    w.next.click()
    w.boxes["summary"].click()
    w.next.click()
    wait()
    assert "offline" in w.status.text(), w.status.text()
    assert not cfg.get(cfg.setupDone)
    w.next.click()
    wait()
    assert calls==[c.BASE,c.LARGE,c.LARGE]
    assert cfg.get(cfg.setupDone) and cfg.get(cfg.welcomeDone)
    assert cfg.get(cfg.defaultModel)==c.LARGE and cfg.get(cfg.liveDefault)==c.BASE
    assert cfg.get(cfg.summaryEnabled)
"""
