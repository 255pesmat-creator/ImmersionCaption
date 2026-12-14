import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from app.immersion.languages import MODULES, resolve, analyze


class LanguageTests(unittest.TestCase):
    def test_missing_and_detected_languages(self):
        self.assertIsNone(resolve("es", "駅です"))
        self.assertIsNone(resolve("auto", "銀行"))
        self.assertEqual(resolve("ja", "銀行").code, "ja")
        self.assertEqual(resolve(None, "映画です").code, "ja")
        self.assertEqual(analyze("Buenos días", "es"), [])

    def test_registration_and_ambiguous_detection(self):
        class Demo:
            code = "demo"
            name = "Demo"

            def matches(self, text, *, automatic):
                return bool(text)

            def analyze(self, text):
                return [text]

        with patch.dict(MODULES, demo=Demo()):
            self.assertEqual(analyze("example", "demo"), ["example"])
            self.assertIsNone(resolve("auto", "映画です"))

    def test_restart_and_missing_output(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as tmp:
            screen = Path(tmp) / "screen.json"
            screen.write_text(json.dumps({"screens": [dict(name="test", x=0, y=0, width=1920,
                                                          height=1080, logicalDpi=96, logicalBaseDpi=96)]}))
            config = Path(tmp) / "config.json"
            config.write_text(json.dumps({"General": {"SetupDone": True}, "Live": {"Language": "ja"},
                                          "Immersion": {"Density": 32, "English": True}}))
            for case in ("first", "restart", "missing"):
                subprocess.run([sys.executable, "-c", SCENARIO, case],
                               env=dict(os.environ, ALC_DATA_DIR=tmp, QT_QPA_PLATFORM=f"offscreen:configfile={screen.parent.name}/screen.json"),
                               cwd=Path(__file__).resolve().parents[1], timeout=35, check=True)
            data = json.loads(config.read_text(encoding="utf8"))
            self.assertEqual(data["Audio"]["OutputName"], "Headphones")
            self.assertEqual(data["Audio"]["DelayMs"], 3500)
            self.assertEqual(data["Immersion"]["LanguageProfiles"]["es"]["density"], 65)


SCENARIO = """
import sys
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
app = QApplication([])
from app.ui.main_window import MainWindow
from app.config import cfg
phase = sys.argv[1]
outputs = ['Speakers'] if phase == 'missing' else ['Speakers', 'Headphones']
with patch('app.ui.main_window.run_async'), patch('app.ui.main_window.warm_up_native_libraries'), \
     patch('app.ui.immersion_page.available_outputs', return_value=outputs), \
     patch('app.audio.monitor.BufferedCapture.start') as start, patch('app.audio.monitor.OutputLease') as lease:
    w = MainWindow()
    try:
        w.show()
        QTest.qWait(450)
        live, study = w.live, w.immersion
        def choose(code):
            live.lang_combo.setCurrentIndex(live._languages.index(code))
        if phase == "first":
            assert study.profile == 'ja', study.profile
            assert study.slider.value() == 32 and study.english.isChecked()
            w.resize(1380, 670)
            live.open_immersion.click()
            QTest.qWait(400)
            study.slider.setValue(45)
            study.original.setChecked(True)
            choose('es')
            assert study.slider.value() == 32
            study.slider.setValue(65)
            study.english.setChecked(False)
            choose('ja')
            study.buffer.click()
            study.output.setCurrentIndex(1)
            study.delay.setCurrentIndex(7)
            study.lead.setCurrentIndex(5)
            study.sync.click()
            study.auto_route.setChecked(True)
        else:
            assert w.stackedWidget.currentWidget() is study
            assert w.size().toTuple() == (1380, 670), w.size()
            assert study.buffer.isChecked() and study.sync.isChecked()
            assert study.auto_route.isChecked()
            if phase == 'missing':
                try:
                    study.route()
                except ValueError:
                    pass
                else:
                    raise AssertionError('Unexpected fallback to another output')
            else:
                assert study.route().output == 'Headphones'
                assert study.route().lead_ms == 500
                assert study.route().synchronized
                study.sync.click()
                assert study.route().delay_ms == 3500
                study.sync.click()
                study.set_session_buffer(False)
                assert cfg.get(cfg.buffered)
                study.set_session_buffer(True)
            choose('es')
            assert study.slider.value() == 65 and not study.english.isChecked()
            choose('ja')
        assert study.slider.value() == 45 and study.english.isChecked() and study.original.isChecked()
        assert not w.controller.is_running and not start.called and not lease.called
    finally:
        w.close()
"""
