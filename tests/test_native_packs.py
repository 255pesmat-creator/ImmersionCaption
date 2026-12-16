"""Native assistance regressions. Profile tests never touch the user's settings."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import native_packs
from app.native_packs.contracts import NativePack


class NativeTests(unittest.TestCase):
    def test_unavailable_pack_uses_english(self):
        for value in ("en", "ja", "zz", "../fake", [], {}, None):
            self.assertIs(native_packs.resolve(value), native_packs.DEFAULT)
        self.assertEqual(native_packs.DEFAULT.code, "en")
        self.assertIn("English", native_packs.DEFAULT.summary_instruction)

    def test_wrong_translation_target_is_rejected(self):
        with self.assertRaises(ValueError):
            NativePack("fr", "French", native_packs.DEFAULT.provider, "French")

    def test_second_provider_is_independent(self):
        provider = Mock(target="fr", live_translate=False)
        provider.translate.return_value = "Bonjour"
        pack = NativePack("fr", "French", provider, "French")
        with patch.object(native_packs, "PACKS", {"fr": pack}):
            self.assertIs(native_packs.resolve("fr"), pack)
            self.assertTrue(pack.same_language("fr"))
            self.assertFalse(pack.same_language("en"))
            self.assertEqual(pack.translate(None, b"audio", "ja"), "Bonjour")
            provider.translate.assert_called_once_with(None, b"audio", "ja")

    def test_whisper_task_and_capabilities(self):
        pack = native_packs.DEFAULT
        self.assertFalse(pack.supports(None))
        self.assertFalse(pack.supports(SimpleNamespace(translate=False)))
        self.assertTrue(pack.supports(SimpleNamespace(translate=True)))
        self.assertTrue(pack.provider.live_translate)
        backend = Mock()
        backend.transcribe.return_value.text = "Hello"
        self.assertEqual(pack.translate(backend, b"audio", ""), "Hello")
        backend.transcribe.assert_called_once_with(b"audio", None, None, True, True)

    def test_synchronized_passthrough_and_worker(self):
        from app.core.controller import AsrWorker
        worker = SimpleNamespace(model=SimpleNamespace(translate=True), backend=Mock(), language=None)
        event = SimpleNamespace(audio=b"audio", language="en", text="Original")
        self.assertEqual(AsrWorker._finish_phrase(worker, event)["text"], event.text)
        worker.backend.transcribe.assert_not_called()
        event.language = "es"
        worker.backend.transcribe.return_value.text = "Translated"
        self.assertEqual(AsrWorker._finish_phrase(worker, event)["text"], "Translated")
        worker.backend.transcribe.assert_called_once_with(event.audio, "es", None, True, True)
        worker.model.translate = False
        self.assertNotIn("text", AsrWorker._finish_phrase(worker, event))
        self.assertEqual(worker.backend.transcribe.call_count, 1)

    def test_english_async_passthrough(self):
        from app.ui.immersion_page import ImmersionPage
        page = Mock(active=True, supported=True)
        page.english.isChecked.return_value = True
        ticket = {}
        backend = Mock()
        ImmersionPage.prepare_english(page, backend, b"audio", "en", ticket)
        self.assertEqual(ticket, {"original": True})
        backend.transcribe.assert_not_called()

    def test_profiles(self):
        old = {"Appearance": {"Language": "zh_TW"}, "Live": {"Language": "ja"},
               "Immersion": {"English": True, "LanguageProfiles": {"ja": {"density": 43}}}}
        for label in ("fresh", "upgrade", "unsupported"):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as folder:
                path = Path(folder, "config.json")
                data = dict(old)
                if label == "unsupported":
                    data["Assistance"] = {"NativeLanguage": "zz"}
                if label != "fresh":
                    path.write_text(json.dumps(data), "utf8")
                code = """
from app.config import cfg, native
assert native.code == cfg.get(cfg.nativeLanguage) == 'en'
cfg.save()
"""
                subprocess.run([sys.executable, "-c", code], check=True, timeout=45,
                               env=dict(os.environ, ALC_DATA_DIR=folder, QT_QPA_PLATFORM="offscreen"))
                saved = json.loads(path.read_text("utf8"))
                self.assertEqual(saved["Assistance"]["NativeLanguage"], "en")
                if label != "fresh":
                    for section, settings in old.items():
                        for key, value in settings.items():
                            self.assertEqual(saved[section][key], value)

