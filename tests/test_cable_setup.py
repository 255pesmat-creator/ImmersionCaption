import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
from unittest import TestCase
from unittest.mock import patch, Mock

from app.audio import cable_setup as cable


class CableSetupTests(TestCase):
    def test_wrong_digest_and_size(self):
        for data in (b"bad", bytes(cable.SIZE), bytes(cable.SIZE + 1)):
            with self.assertRaises(ValueError):
                cable.verify(data)

    def test_block_before_launch(self):
        with patch.object(cable, "_launch") as launch, patch.object(cable, "status") as state:
            state.return_value = "ready"
            with self.assertRaises(RuntimeError):
                cable.install(b"bad", 0)
            state.return_value = "missing"
            with self.assertRaises(ValueError):
                cable.install(b"bad", 0)
            launch.assert_not_called()

    def test_download_cancellation(self):
        stop = Event()
        stop.set()
        with patch.object(cable, "build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(bytes(12))
            with self.assertRaises(cable.Cancelled):
                cable.download(Mock(), stop)

    def test_signature_failure_blocks_launch(self):
        with patch.object(cable, "_launch") as launch, patch.object(cable, "status", return_value="missing"), \
                patch.object(cable, "verify"), patch.object(cable.zipfile, "ZipFile"), \
                patch.object(cable.subprocess, "run", return_value=Mock(returncode=1)):
            with self.assertRaisesRegex(ValueError, "signature"):
                cable.install(b"unused", 0)
            launch.assert_not_called()

    def test_wizard(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-c", SCENARIO], cwd=Path(__file__).resolve().parents[1],
                           timeout=40, check=True, env=dict(os.environ, ALC_DATA_DIR=tmp, QT_QPA_PLATFORM="offscreen"))


SCENARIO = """
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from app.ui import cable_setup as ui
app = QApplication([])
def sync(fn, done, parent, error):
    done(fn())
with patch.object(ui,"run_async",sync), patch.object(ui.driver,"status",return_value="ready") as status, \
     patch.object(ui.driver,"download",return_value=b"verified") as download, patch.object(ui.driver,"install",return_value=0) as install:
    dialog = ui.CableSetup(None)
    assert dialog.action.isHidden()
    for state in ("format", "restart"):
        status.return_value = state
        dialog.check.click()
        assert dialog.action.isHidden()
    status.return_value = "missing"
    dialog.check.click()
    assert not dialog.action.isHidden()
    dialog.action.click()
    download.assert_called_once()
    install.assert_not_called()
    assert dialog.action.text()=="Open installer"
    dialog.action.click()
    install.assert_called_once()
    assert "restart Windows" in dialog.message.text()
    dialog.close()
"""
