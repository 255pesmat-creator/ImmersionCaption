import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from app.immersion import pack_store as store


class PackStoreTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.enterContext(patch.object(store, "local_data_dir", return_value=self.path))

    def archive(self, prefix="packs/ja", component=""):
        self.file = self.path / "test.zip"
        with ZipFile(self.file, "w") as z:
            z.writestr(prefix + "/pack.json", json.dumps(dict(code="ja", version="1", api=1)))
        return store.Release("ja", "Japanese", "1", hashlib.sha256(self.file.read_bytes()).hexdigest(), component)

    def test_lifecycle(self):
        item = self.archive()
        item.install(self.file)
        self.assertTrue((item.folder / "pack.json").exists())
        item.enable(False)
        self.assertTrue(item.disabled)
        item.enable(True)
        self.assertFalse(item.disabled)
        item.pending().touch()
        with patch("PySide6.QtCore.QFile.moveToTrash", return_value=(False, "")):
            item.cleanup()
        self.assertTrue(item.pending().exists())

    def test_invalid(self):
        item = self.archive()
        self.file.write_bytes(b"modified")
        with self.assertRaises(ValueError):
            item.install(self.file)
        self.assertFalse(item.folder.exists())

    def test_layout(self):
        item = self.archive("packs/ja/../es")
        with self.assertRaises(ValueError):
            item.install(self.file)

    def test_component(self):
        item = self.archive("components/ja/sample", "sample")
        with patch.object(store, "CATALOG", (item,)):
            item.install(self.file)
            self.assertEqual(store.component_folder("ja", "sample"), item.folder)
            item.enable(False)
            self.assertIsNone(store.component_folder("ja", "sample"))

    def test_cancel_during_extraction(self):
        item = self.archive()
        progress = []
        with self.assertRaises(store.Cancelled):
            item.install(self.file, progress.append, lambda: bool(progress))
        self.assertFalse(item.folder.exists())
        self.assertEqual(list(item.root.iterdir()), [])

    def test_download(self):
        from dataclasses import replace
        import io
        item = replace(self.archive(), filename="Japanese.zip", size=self.file.stat().st_size)
        address = store.source_for(item, "https://example.org/releases/")
        self.assertEqual(address, "https://example.org/releases/Japanese.zip")
        with patch.object(store, "build_opener") as op:
            op.return_value.open.return_value = io.BytesIO(self.file.read_bytes())
            progress = []
            item.install(address, progress.append)
        self.assertEqual(progress[-1], 100)
        self.assertEqual(progress, sorted(progress))
        self.assertTrue(item.folder.is_dir())

    def test_transport(self):
        for url in ("http://example.org/pkg", "file:///abc", "https://user:secret@example.org/"):
            with self.assertRaises(ValueError):
                store.check_url(url)
        self.assertEqual(store.check_url("http://127.0.0.1:8000"), "http://127.0.0.1:8000")

    def test_oversize(self):
        from dataclasses import replace
        item = replace(self.archive(), size=1)
        with self.assertRaises(ValueError):
            item.install(self.file)
        self.assertFalse(item.folder.exists())

    def test_local_source(self):
        from dataclasses import replace
        item = replace(self.archive(), filename="test.zip")
        self.assertEqual(store.source_for(item, str(self.path)), self.file)
        with patch.object(store, "app_dir", return_value=self.path):
            self.assertEqual(store.source_for(item), self.file)
