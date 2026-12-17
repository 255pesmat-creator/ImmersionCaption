"""First launch, before the study modules and main window are constructed."""
from threading import Event

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget, QStackedWidget
from qfluentwidgets import (BodyLabel, CaptionLabel, CheckBox, ComboBox, PrimaryPushButton,
                            ProgressBar, PushButton, SubtitleLabel, TitleLabel, isDarkTheme)
from .. import components
from ..config import cfg
from .download import format_bytes
from ..immersion.pack_store import CATALOG, Cancelled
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
        self.setMinimumWidth(580)
        self.skipped = False
        self.stop = None
        self.packs = [r for r in CATALOG if not r.component]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(9)
        layout.addWidget(TitleLabel("Welcome to ImmersionCaption", self))
        self.heading = BodyLabel("1 of 2   ·   Language and listening", self)
        layout.addWidget(self.heading)
        self.pages = QStackedWidget(self)
        layout.addWidget(self.pages)
        self.form = QWidget(self)
        self.pages.addWidget(self.form)
        grid = QVBoxLayout(self.form)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setSpacing(7)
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
        self.recordings = CheckBox(self)
        grid.addWidget(self.recordings)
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
        self.cable = PushButton("VB-CABLE setup…", self)
        self.cable.clicked.connect(self.setup_cable)
        grid.addWidget(self.cable, 0, Qt.AlignLeft)
        grid.addSpacing(6)
        self.updates = CheckBox("Check GitHub for updates once a day at startup", self)
        self.updates.setChecked(cfg.get(cfg.updateChecks))
        grid.addWidget(self.updates)
        downloads = QWidget(self)
        self.pages.addWidget(downloads)
        choices = QVBoxLayout(downloads)
        choices.setContentsMargins(0, 8, 0, 0)
        choices.setSpacing(14)
        choices.addWidget(SubtitleLabel("Choose downloads", self))
        self.pack_list = BodyLabel(self)
        self.pack_list.setWordWrap(True)
        self.pack_list.setMinimumHeight(40)
        choices.addWidget(self.pack_list)
        self.components = list(components.options(cfg.get(cfg.device) != "cpu"))
        self.boxes = {}
        for item in self.components:
            box = CheckBox(item.title, self)
            box.setChecked(item.recommended)
            box.toggled.connect(self.refresh)
            self.boxes[item.key] = box
            choices.addWidget(box)
        self.guide = CaptionLabel(self)
        self.guide.setWordWrap(True)
        choices.addWidget(self.guide)
        choices.addStretch()
        choices.addWidget(CaptionLabel("You can add more models and tools later in Settings.", self))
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
        self.back = PushButton("Back", self)
        self.back.clicked.connect(lambda: self.page(0))
        self.back.hide()
        row.addWidget(self.back)
        row.addStretch()
        self.next = PrimaryPushButton("Continue", self)
        self.next.setMinimumWidth(180)
        self.next.clicked.connect(self.begin)
        row.addWidget(self.next)
        layout.addLayout(row)
        self.progress.connect(self.report)
        self.language.currentIndexChanged.connect(self.refresh)
        self.voice.toggled.connect(self.refresh)
        self.recordings.toggled.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.playback)
        self.route.toggled.connect(self.update_hint)
        self.playback()

    def page(self, index):
        self.pages.setCurrentIndex(index)
        self.back.setVisible(bool(index))
        self.heading.setText("2 of 2   ·   Components" if index else "1 of 2   ·   Language and listening")
        self.refresh()

    def selected(self):
        code = self.language.currentData()
        extras = {"voice": self.voice, "recordings": self.recordings}
        return [r for r in CATALOG if r.code == code and
                (not r.component or r.component in extras and extras[r.component].isChecked())]

    def pack_items(self):
        return [components.pack(r, cfg.get(cfg.packSource)) for r in self.selected()]

    def plan(self):
        return self.pack_items() + [item for item in self.components if self.boxes[item.key].isChecked()]

    def refresh(self, *_):
        code = self.language.currentData()
        for kind, box in (("voice", self.voice), ("recordings", self.recordings)):
            release = next((r for r in CATALOG if r.code == code and r.component == kind), None)
            box.setVisible(bool(release))
            if release:
                label = "installed" if components.current_pack(release) else format_bytes(release.size)
                box.setText(f"{release.name} · {label}")
        self.tools.setText("Choose the spoken language later in Settings → Languages."
                           if code == "auto" else "Includes the dictionary, inline hints and reading tools.")
        self.next.setEnabled(not self.mode.currentIndex() or self.output.currentIndex() >= 0)
        if not self.pages.currentIndex():
            self.status.setText("Next, choose speech models and optional downloads.")
            self.next.setText("Continue")
            return
        self.pack_list.setText("  •  ".join(
            f"{item.title} ({'ready' if item.ready() else format_bytes(item.size)})"
            for item in self.pack_items()) or "Speech recognition only · no language pack")
        for item in self.components:
            box = self.boxes[item.key]
            ready = item.ready()
            box.setText(f"{item.title}   ·   {'Installed' if ready else format_bytes(item.size)}")
            box.setEnabled(not ready or item.key != "cuda")
        pending = [item for item in self.plan() if not item.ready()]
        size = sum(item.size for item in pending)
        warning = components.space_warning(pending)
        self.status.setText(warning or (f"Estimated download   ·   {format_bytes(size)}" if size else "No downloads needed."))
        self.next.setText("Try anyway" if warning else "Download and install" if pending else "Open app")
        self.guide.setText("Base is fast for live speech. Large V3 supports English translation and may be slow on CPU. "
                           "Only one speech model runs at a time. Summaries run locally when requested."
                           if any(x.key in (components.BASE, components.LARGE) for x in self.plan()) else
                           "No speech model selected. Install one in Models before starting captions.")

    def update_hint(self, *_):
        if not self.mode.currentIndex():
            text = "Start immediately with system audio. No virtual cable required."
        elif not self.output.count():
            text = "Requires VB-CABLE and a 48 kHz stereo output. Use VB-CABLE setup below or choose Live."
        else:
            route = ("All default audio will be redirected only during capture." if self.route.isChecked()
                     else "Manually route your audio app to CABLE Input before starting.")
            text = "Audio is delayed 9–12 seconds. Video stays live. " + route
        self.help.setText(text)

    def setup_cable(self):
        from .cable_setup import open_setup
        open_setup(self)
        self.playback()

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
        self.cable.setVisible(True)
        self.update_hint()
        self.refresh()

    def skip_or_cancel(self):
        if self.stop:
            self.stop.set()
            self.skip.setEnabled(False)
            self.status.setText("Stopping after the current transfer…")
        else:
            if self.pages.currentIndex():
                self.finish()
                return
            self.skipped = True
            cfg.set(cfg.setupDone, True)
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
        if not self.pages.currentIndex():
            self.page(1)
            return
        items = self.plan()
        if all(item.ready() for item in items):
            self.finish()
            return
        self.pages.setEnabled(False)
        self.back.setEnabled(False)
        self.next.setEnabled(False)
        self.skip.setText("Cancel")
        self.stop = stop = Event()
        self.bar.setValue(0)
        self.bar.show()
        self.status.setText("Preparing downloads…")

        def install():
            try:
                components.install_selected(items, stop, self.progress.emit)
            except Cancelled:
                return "Cancelled. Completed components are kept."
            return None
        run_async(install, self.finish, self, self.finish)

    def finish(self, error=None):
        self.stop = None
        self.bar.hide()
        if error:
            self.pages.setEnabled(True)
            self.back.setEnabled(True)
            self.skip.setEnabled(True)
            self.skip.setText("Skip for now")
            self.refresh()
            self.status.setText(error[:160] + " Retry, change your choices or skip.")
            self.next.setText("Retry")
            return
        installed = {item.key for item in self.plan() if item.ready()}
        if components.BASE in installed or components.LARGE in installed:
            live = components.BASE if components.BASE in installed else components.LARGE
            study = components.LARGE if components.LARGE in installed else components.BASE
            cfg.set(cfg.liveDefault, live)
            cfg.set(cfg.defaultModel, study)
            cfg.set(cfg.automaticModel, False)
        if "summary" in installed:
            cfg.set(cfg.summaryEnabled, True)
        cfg.set(cfg.setupDone, True)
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
