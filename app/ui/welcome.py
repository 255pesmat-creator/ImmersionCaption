"""First launch, before the study modules and main window are constructed."""
from threading import Event

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (BodyLabel, CaptionLabel, CheckBox, ComboBox, PrimaryPushButton,
                            ProgressBar, PushButton, SubtitleLabel, TitleLabel, isDarkTheme)
from ..config import cfg
from ..immersion.pack_store import CATALOG, Cancelled, source_for
from .async_utils import run_async
from .icons import app_icon


class Welcome(QDialog):
    progress = Signal(str, int)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("ImmersionCaption • First launch")
        self.setWindowIcon(app_icon())
        self.setObjectName("welcome")
        self.setStyleSheet("QDialog#welcome {background:" + ("#202020" if isDarkTheme() else "#f7f8fb") + "}")
        self.setMinimumWidth(560)
        self.skipped = False
        self.stop = None
        self.packs = [r for r in CATALOG if not r.component]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(12)
        layout.addWidget(TitleLabel("Welcome to ImmersionCaption", self))
        layout.addWidget(BodyLabel("Choose your study tools. Next, set up speech recognition.", self))
        self.form = QWidget(self)
        layout.addWidget(self.form)
        grid = QVBoxLayout(self.form)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setSpacing(10)
        grid.addWidget(SubtitleLabel("What are you learning?", self))
        self.language = ComboBox(self)
        for item in self.packs:
            self.language.addItem(item.name, userData=item.code)
        self.language.addItem("Other language • Auto-detect speech only", userData="auto")
        grid.addWidget(self.language)
        self.tools = CaptionLabel(self)
        self.tools.setWordWrap(True)
        grid.addWidget(self.tools)
        self.voice = CheckBox(self)
        self.voice.setChecked(True)
        grid.addWidget(self.voice)
        grid.addSpacing(6)
        grid.addWidget(SubtitleLabel("How would you like to listen?", self))
        self.mode = ComboBox(self)
        self.mode.addItems(["Live • No added delay", "Synchronized • Delayed audio with completed captions"])
        grid.addWidget(self.mode)
        self.output = ComboBox(self)
        grid.addWidget(self.output)
        self.route = CheckBox("Switch Windows output on Start and restore on Stop", self)
        grid.addWidget(self.route)
        self.help = CaptionLabel(self)
        self.help.setWordWrap(True)
        grid.addWidget(self.help)
        self.cable = PushButton("VB-CABLE setup information ↗", self)
        self.cable.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://vb-audio.com/Cable/")))
        grid.addWidget(self.cable, 0, Qt.AlignLeft)
        grid.addSpacing(6)
        self.updates = CheckBox("Check GitHub for updates once a day at startup", self)
        self.updates.setChecked(cfg.get(cfg.updateChecks))
        grid.addWidget(self.updates)
        self.status = CaptionLabel(self)
        self.status.setMaximumWidth(525)
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        layout.addWidget(self.status)
        self.bar = ProgressBar(self)
        self.bar.hide()
        layout.addWidget(self.bar)
        row = QHBoxLayout()
        self.skip = PushButton("Skip for now", self)
        self.skip.clicked.connect(self.skip_or_cancel)
        row.addWidget(self.skip)
        row.addStretch()
        self.next = PrimaryPushButton("Continue", self)
        self.next.setMinimumWidth(180)
        self.next.clicked.connect(self.begin)
        row.addWidget(self.next)
        layout.addLayout(row)
        self.progress.connect(self.report)
        self.language.currentIndexChanged.connect(self.refresh)
        self.voice.toggled.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.playback)
        self.route.toggled.connect(self.update_hint)
        self.playback()

    def selected(self):
        code = self.language.currentData()
        return [r for r in CATALOG if r.code == code and
                (not r.component or (r.component == "voice" and self.voice.isChecked()))]

    def refresh(self, *_):
        code = self.language.currentData()
        voice = next((r for r in CATALOG if r.code == code and r.component == "voice"), None)
        self.voice.setVisible(bool(voice))
        if voice:
            label = "installed" if voice.available_folder().is_dir() else f"{voice.size/1e6:.1f} MB"
            self.voice.setText(f"Include offline pronunciation • {voice.name} ({label})")
        self.tools.setText("Study packs are optional. Choose the spoken language later in Settings → Languages."
                           if code == "auto" else "Includes the dictionary, inline hints and reading tools.")
        size = sum(r.size for r in self.selected() if not r.available_folder().is_dir())
        self.status.setText(f"Study tools to install • {size/1e6:.1f} MB" if size else "No additional study files needed.")
        self.next.setText("Install and continue" if size else "Continue")
        self.next.setEnabled(not self.mode.currentIndex() or self.output.currentIndex() >= 0)

    def update_hint(self, *_):
        if not self.mode.currentIndex():
            text = "Start immediately with system audio. No virtual cable required."
        elif not self.output.count():
            text = "Requires VB-CABLE and a 48 kHz stereo output. Install the driver separately, then restart setup or choose Live."
        else:
            route = ("All default audio will be redirected only during capture." if self.route.isChecked()
                     else "Manually route your audio app to CABLE Input before starting.")
            text = "Audio is delayed 9–12 seconds. Video stays live. " + route
        self.help.setText(text)

    def playback(self, *_):
        sync = bool(self.mode.currentIndex())
        if sync:
            from ..audio.monitor import available_outputs
            self.output.clear()
            try:
                self.output.addItems(available_outputs())
            except (OSError, ValueError, RuntimeError):
                pass
        self.output.setVisible(sync and self.output.count() > 0)
        self.route.setVisible(sync and self.output.count() > 0)
        self.cable.setVisible(sync)
        self.update_hint()
        self.refresh()

    def skip_or_cancel(self):
        if self.stop:
            self.stop.set()
            self.skip.setEnabled(False)
            self.status.setText("Stopping after the current transfer…")
        else:
            self.skipped = True
            cfg.set(cfg.welcomeDone, True)
            self.reject()

    def reject(self):
        if self.stop:
            self.skip_or_cancel()
            return
        super().reject()

    def report(self, name, percent):
        if self.stop and not self.stop.is_set():
            self.status.setText(f"Installing {name} • {percent}%")
            self.bar.setValue(percent)

    def begin(self):
        if self.stop:
            return
        items = self.selected()
        if all(item.available_folder().is_dir() and not item.disabled and not item.pending().exists()
               for item in items):
            self.finish()
            return
        self.form.setEnabled(False)
        self.next.setEnabled(False)
        self.skip.setText("Cancel")
        self.stop = stop = Event()
        self.bar.setValue(0)
        self.bar.show()
        self.status.setText("Preparing study tools…")
        source = cfg.get(cfg.packSource)

        def install():
            try:
                for item in items:
                    if stop.is_set():
                        raise Cancelled()
                    if item.pending().exists():
                        raise ValueError("A pack is scheduled for removal. Restart and try again.")
                    if item.available_folder().is_dir():
                        if item.disabled:
                            item.enable(True)
                        continue
                    path = source_for(item, source)
                    if not path:
                        raise ValueError("No download source. Use Pack downloads for offline installation.")
                    item.install(path, lambda n: self.progress.emit(item.name, n), stop.is_set)
            except Cancelled:
                return "Cancelled. Completed components are kept."
            return None
        run_async(install, self.finish, self, self.finish)

    def finish(self, error=None):
        self.stop = None
        self.bar.hide()
        if error:
            self.form.setEnabled(True)
            self.skip.setEnabled(True)
            self.skip.setText("Skip for now")
            self.refresh()
            self.status.setText(error[:220] + " Retry or skip and use Pack downloads later.")
            return
        sync = bool(self.mode.currentIndex())
        cfg.set(cfg.language, self.language.currentData())
        cfg.set(cfg.buffered, sync)
        cfg.set(cfg.synchronized, sync)
        cfg.set(cfg.autoRoute, sync and self.route.isChecked())
        if sync:
            cfg.set(cfg.outputName, self.output.currentText())
        cfg.set(cfg.lastStudy, True)
        cfg.set(cfg.updateChecks, self.updates.isChecked())
        cfg.set(cfg.welcomeDone, True)
        self.accept()
