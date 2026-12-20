import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import browser_host as host


class BrowserRegistration(unittest.TestCase):
    def test_origin_and_manifest(self):
        with patch.object(host, "STORE_ID", ""):
            data = host.description()
        self.assertEqual(data["allowed_origins"], ["chrome-extension://eihegbknffcjnoblfijmcefkanhapbgb/"])
        self.assertEqual(data["type"], "stdio")
        self.assertEqual(host.dispatch(["chrome-extension://unrelated/"]), 1)
        self.assertIsNone(host.dispatch(["--minimized"]))

    def test_release_origin_pair(self):
        self.assertEqual(host.description()["allowed_origins"], [
            "chrome-extension://eihegbknffcjnoblfijmcefkanhapbgb/",
            "chrome-extension://faonihhkkbbllpbgpdikbeehcoloehcl/",
        ])
        self.assertEqual(host.dispatch(["chrome-extension://" + "b"*32 + "/"]), 1)

    def test_store_origin_is_explicit(self):
        with patch.object(host, "STORE_ID", "a"*32):
            self.assertEqual(host.description()["allowed_origins"],
                             [host.origin(), "chrome-extension://"+"a"*32+"/"])
            self.assertEqual(host.dispatch(["chrome-extension://"+"a"*32+"/extra"]), 1)
        with patch.object(host, "STORE_ID", "*"), self.assertRaises(ValueError):
            host.allowed_origins()

    def test_existing_registration_is_protected(self):
        with patch.object(host, "owner", return_value=Path("other/manifest.json")), \
                patch.dict("sys.modules", {"winreg": unittest.mock.Mock()}) as modules:
            with self.assertRaises(RuntimeError):
                host.configure(True)
            host.configure(False)
            self.assertFalse(modules["winreg"].mock_calls)

    def test_register_repair_remove(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "native-host.json"
            with patch.object(host, "MANIFEST", path), patch.object(host, "FROZEN", True), \
                    patch.object(host, "owner", return_value=None) as owner, \
                    patch.dict("sys.modules", {"winreg": unittest.mock.Mock()}) as modules:
                reg = modules["winreg"]
                reg.CreateKey.return_value = unittest.mock.MagicMock()
                host.configure(True)
                self.assertEqual(reg.SetValueEx.call_args.args[-1], str(path))
                owner.return_value = path
                self.assertEqual(json.loads(path.read_text()), host.description())
                path.write_text("{}")
                self.assertIn("repair", host.status())
                host.configure(True)
                self.assertIn("Registered", host.status())
                host.configure(False)
                reg.DeleteKey.assert_called_once_with(reg.HKEY_CURRENT_USER, host.KEY)
                self.assertFalse(path.exists())

    def test_optional_timing_api(self):
        from app.core.subtitle_timing import timing_units
        class LegacyPack:
            def hover_words(self, text):
                return ((0, 1), (1, 3))
        self.assertEqual(timing_units("駅です", LegacyPack()), [(0, 1, 1), (1, 3, 2)])

    def test_contact(self):
        with tempfile.TemporaryDirectory() as folder, patch("app.paths.local_data_dir", return_value=Path(folder)):
            host.record_contact("https://example.com/")
            self.assertFalse(list(Path(folder).iterdir()))
            host.record_contact("0.17.5")
            self.assertIn("0.17.5", host.last_contact())
