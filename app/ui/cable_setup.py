"""User-initiated VB-Audio setup shared by first launch and Audio settings."""
from threading import Event

from PySide6.QtCore import Qt, Signal, QUrl
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout
from qfluentwidgets import (BodyLabel, CaptionLabel, HyperlinkLabel, PrimaryPushButton,
                            ProgressBar, PushButton, SubtitleLabel, isDarkTheme)

from ..audio import cable_setup as driver
from .async_utils import run_async

MESSAGES = {
    "ready": "VB-CABLE is ready. Choose your headphones or speakers for synchronized playback.",
    "format": "VB-CABLE is detected. In Windows Sound settings, enable both cable endpoints and set "
              "CABLE Output and your headphones or speakers to 48 kHz stereo. Restart Windows if just installed.",
    "restart": "A driver is registered but the cable is unavailable. Restart Windows and check that "
               "CABLE Input and CABLE Output are enabled in Sound settings.",
    "missing": "VB-CABLE was not detected. Download the standard Windows driver directly from VB-Audio (1.32 MB).",
}


class CableSetup(QDialog):
    progress = Signal(int)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("VB-CABLE setup")
        self.setObjectName("cableSetup")
        self.setStyleSheet("QDialog#cableSetup { background: " + ("#202020" if isDarkTheme() else "#f7f8fb") + " }")
        self.setFixedWidth(504)
        self.busy = False
        self.stop = None
        self.archive = None
        column = QVBoxLayout(self)
        column.setContentsMargins(24, 22, 24, 22)
        column.setSpacing(12)
        column.addWidget(SubtitleLabel("Synchronized system audio", self))
        for text in ("VB-CABLE routes system sound through ImmersionCaption for delayed playback. "
                     "Live captions and local files work without it.",
                     "VB-Audio’s installer requires administrator approval. It may change your default "
                     "audio devices. Restart Windows after installation. The app will not restart your PC."):
            label = BodyLabel(text, self)
            label.setWordWrap(True)
            column.addWidget(label)
        credit = CaptionLabel("VB-CABLE is donationware by VB-Audio. Contributions are welcome.", self)
        credit.setWordWrap(True)
        column.addWidget(credit)
        links = QHBoxLayout()
        links.addWidget(HyperlinkLabel(QUrl("https://www.vb-cable.com/"), "www.vb-cable.com ↗", self))
        links.addWidget(HyperlinkLabel(QUrl("https://vb-audio.com/Services/licensing.htm"), "Licensing and donations ↗", self))
        links.addStretch()
        column.addLayout(links)
        self.message = BodyLabel("", self)
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        column.addWidget(self.message)
        self.bar = ProgressBar(self)
        self.progress.connect(self.bar.setValue)
        self.bar.hide()
        column.addWidget(self.bar)
        row = QHBoxLayout()
        self.close_button = PushButton("Close", self)
        self.close_button.clicked.connect(self.reject)
        self.check = PushButton("Check again", self)
        self.check.clicked.connect(self.probe)
        self.action = PrimaryPushButton("Download VB-CABLE", self)
        self.action.clicked.connect(self.begin)
        self.action.hide()
        row.addWidget(self.close_button)
        row.addStretch()
        row.addWidget(self.check)
        row.addWidget(self.action)
        column.addLayout(row)
        self.probe()

    def probe(self):
        self.waiting("Checking Windows audio devices…")
        run_async(driver.status, self.detected, self, self.failed)

    def detected(self, state):
        self.done_waiting(MESSAGES[state])
        self.action.setVisible(state == "missing")

    def waiting(self, text):
        self.busy = True
        self.check.setEnabled(False)
        self.action.setEnabled(False)
        self.close_button.setEnabled(self.stop is not None)
        self.message.setText(text)

    def done_waiting(self, text):
        self.busy = False
        self.stop = None
        self.check.setEnabled(True)
        self.close_button.setEnabled(True)
        self.close_button.setText("Close")
        self.action.setEnabled(True)
        self.message.setText(text)
        self.bar.hide()

    def reject(self):
        if self.stop:
            self.stop.set()
            self.close_button.setEnabled(False)
            self.message.setText("Cancelling download…")
        elif not self.busy:
            super().reject()

    def failed(self, text):
        self.done_waiting("Setup could not continue. " + text[:200])

    def begin(self):
        if self.busy:
            return
        data = self.archive
        if data is None:
            self.stop = stop = Event()
            self.waiting("Downloading from VB-Audio…")
            self.close_button.setText("Cancel")
            self.bar.setValue(0)
            self.bar.show()

            def fetch():
                try:
                    return driver.download(self.progress.emit, stop)
                except driver.Cancelled:
                    return None
            run_async(fetch, self.downloaded, self, self.failed)
        else:
            owner = int(self.winId())
            self.waiting("Verifying the publisher. Follow the Windows prompt and VB-Audio setup window.")

            def launch():
                try:
                    return driver.install(data, owner)
                except driver.Cancelled:
                    return None
            run_async(launch, self.closed_installer, self, self.failed)

    def downloaded(self, data):
        if data is None or self.stop.is_set():
            self.done_waiting("Download cancelled.")
            return
        self.archive = data
        self.done_waiting("Download verified. Open VB-Audio’s installer and select Install Driver to proceed.")
        self.action.setText("Open installer")

    def closed_installer(self, code):
        if code is None:
            self.done_waiting("Administrator approval cancelled.")
            return
        self.action.hide()
        self.done_waiting("VB-Audio setup closed. If you installed the driver, restart Windows and check again "
                          "in Settings → Audio. You can continue with Live in the meantime."
                          + (f" Installer exit code {code}." if code else ""))


def open_setup(parent):
    dialog = CableSetup(parent)
    dialog.exec()
    dialog.deleteLater()
