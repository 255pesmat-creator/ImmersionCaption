"""Manage the optional model independently of learning packs."""
from threading import Event
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QMessageBox
from qfluentwidgets import ComboBox, TitleLabel, BodyLabel, CaptionLabel, CheckBox, PushButton, PrimaryPushButton, ProgressBar
from ..config import cfg, native
from ..summary import component
from ..components import discussion
from .async_utils import run_async


class SummarySettings(QWidget):
    progress = Signal(int)
    availability = Signal(bool)

    def __init__(self, service, parent):
        super().__init__(parent)
        self.service = service
        self.transfer = None
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(14)
        box.addWidget(TitleLabel("Discussion summary", self))

        def label(kind, text):
            item = kind(text, self)
            item.setWordWrap(True)
            item.setTextFormat(Qt.PlainText)
            box.addWidget(item)
            return item

        label(BodyLabel, "Qwen3 1.7B · Local CPU engine")
        label(CaptionLabel, "Optional download of 1.14 GB from Hugging Face and GitHub. "
              "Includes Q4_K_M model weights and llama.cpp for Windows x64. "
              "Allow 1.4 GB of free storage and about 2 GB of memory during use.")
        self.state = label(BodyLabel, "")
        self.bar = ProgressBar(self)
        self.bar.setRange(0, 100)
        self.progress.connect(self.bar.setValue)
        box.addWidget(self.bar)
        row = QHBoxLayout()
        box.addLayout(row)

        def button(kind, name, callback):
            b = kind(name, self)
            b.clicked.connect(callback)
            row.addWidget(b)
            return b

        self.download = button(PrimaryPushButton, "Download engine", self.install)
        self.cancel = button(PushButton, "Cancel download", self.abort)
        self.remove = button(PushButton, "Remove", self.confirm_remove)
        row.addStretch()
        self.enabled = CheckBox("Enable local summary engine", self)
        self.enabled.clicked.connect(self.toggle)
        box.addWidget(self.enabled)
        label(CaptionLabel, f"Output language · {native.name}. Runs locally on two lower-priority CPU threads.")

        def choice(title, labels, setting):
            line = QHBoxLayout()
            line.addWidget(BodyLabel(title, self))
            line.addStretch()
            combo = ComboBox(self)
            combo.setAccessibleName(title)
            combo.addItems(labels)
            values = list(setting.options)
            combo.setCurrentIndex(values.index(cfg.get(setting)))
            combo.currentIndexChanged.connect(lambda i: cfg.set(setting, values[i]) if i >= 0 else None)
            line.addWidget(combo)
            box.addLayout(line)
            return combo

        self.priority = choice("Performance", list(cfg.summaryPriority.options), cfg.summaryPriority)
        self.description = label(CaptionLabel, "")
        self.priority.currentTextChanged.connect(self.describe)
        self.describe(self.priority.currentText())
        self.idle_time = choice("Unload after inactivity",
                                [f"{n} minute" if n == 1 else f"{n} minutes" for n in cfg.summaryIdle.options],
                                cfg.summaryIdle)
        row = QHBoxLayout()
        box.addLayout(row)
        self.test = button(PrimaryPushButton, "Test with sample", self.try_sample)
        self.unload = button(PushButton, "Unload", self.unload_model)
        row.addStretch()
        label(CaptionLabel, "This version tests a built-in café conversation. No session audio or captions "
              "are used for the test. For your own captions, use the summary panel or Quick recap.")
        self.message = label(BodyLabel, "")
        service.changed.connect(self.refresh)
        service.failed.connect(self.message.setText)
        service.ready.connect(self.result)
        self.refresh()

    def describe(self, mode):
        self.description.setText({
            "Responsive": "Start immediately, even during buffering. This may slow playback on busy systems.",
            "Balanced": "Wait up to two seconds during buffering. Start immediately when paused.",
            "Conservative": "Allow up to five seconds for transcription to catch up. Start immediately when paused."
        }[mode])

    def unload_model(self):
        self.service.disable()
        self.message.clear()

    def result(self, kind, text, _):
        if kind == 'sample':
            self.message.setText("Sample recap · " + text)

    def try_sample(self):
        self.message.setText("Running local test…")
        self.service.request(sample=True)

    def toggle(self, on):
        cfg.set(cfg.summaryEnabled, on)
        self.message.clear()
        self.refresh()

    def refresh(self):
        have = component.installed()
        busy = self.transfer is not None
        queued = self.service.pending is not None
        active = self.service.job is not None or queued
        loaded = self.service.loaded
        self.state.setText("Downloading and verifying…" if busy else "Recap queued" if queued else
                           "Generating…" if active else
                           "Loaded" if loaded else "Installed · Unloaded" if have else
                           "Incomplete installation" if component.folder().exists() else "Not installed")
        self.bar.setVisible(busy)
        self.download.setVisible(not busy and not have)
        self.cancel.setVisible(busy)
        self.remove.setVisible(not busy and component.folder().exists())
        self.remove.setEnabled(not active)
        self.availability.emit(have and not busy)
        self.enabled.setEnabled(have and not busy)
        self.enabled.setChecked(have and cfg.get(cfg.summaryEnabled))
        self.test.setEnabled(have and self.enabled.isChecked() and not active and not busy)
        self.unload.setEnabled(loaded or active)

    def abort(self):
        if self.transfer:
            self.transfer.set()
            self.cancel.setEnabled(False)

    def install(self):
        if self.transfer:
            return
        self.message.clear()
        self.transfer = cancel = Event()
        self.bar.setValue(0)
        self.cancel.setEnabled(True)
        self.refresh()

        def finish(error=None):
            self.transfer = None
            self.refresh()
            self.message.setText("Download cancelled." if cancel.is_set() and not component.installed()
                                 else error or "Installed. Enable the engine to run a local test.")

        def download():
            try:
                discussion().install(self.progress.emit, cancel)
            except component.Cancelled:
                return "Download cancelled."

        run_async(download, finish, self, finish)

    def confirm_remove(self):
        if QMessageBox.question(self, "Remove summary engine?",
                                "Remove the local Qwen3 model and its CPU runtime?") != QMessageBox.Yes:
            return
        self.toggle(False)
        try:
            component.remove()
        except OSError as error:
            self.message.setText(str(error))
        self.refresh()

