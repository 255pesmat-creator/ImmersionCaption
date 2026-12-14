"""Pack-provided readings, shared playback and per-language preferences."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QToolTip
from qfluentwidgets import CaptionLabel, CheckBox, PushButton, Slider, TitleLabel

from ..config import cfg
from ..immersion.languages import MODULES
from ..audio.pronunciation import play, MISSING_VOICE
from ..paths import local_data_dir
from .async_utils import run_async


def options(code):
    return cfg.get(cfg.pronunciation).get(code, {})


class ListenButton(PushButton):
    def __init__(self, page, parent):
        super().__init__(parent)
        self.setText("▶  Listen")
        self.page = page
        self.entry = None
        self.clicked.connect(self.listen)
        cfg.pronunciation.valueChanged.connect(self.refresh)
        self.hide()

    def bind(self, entry):
        self.entry = entry
        self.refresh()

    def refresh(self, *_):
        entry = self.entry
        self.provider = getattr(MODULES.get(entry.language), "pronunciation", None) if entry else None
        self.setVisible(bool(self.provider and options(entry.language).get("enabled", True)
                             and self.provider.reading(entry)))

    def listen(self):
        provider, entry = self.provider, self.entry
        if not provider or not entry:
            return
        settings = dict(options(entry.language))
        output = ""
        if self.page.buffer.isChecked():
            output = self.page.output.currentText()
        self.requested = (entry.language, provider.component)
        self.setEnabled(False)
        self.setText("Playing…")
        run_async(lambda: play(provider, entry, settings, output), self.finish, self, self.finish)

    def finish(self, error=None):
        self.setEnabled(True)
        self.setText("▶  Listen")
        if error == MISSING_VOICE:
            self.page.voiceRequested.emit(*self.requested)
        elif error:
            QToolTip.showText(self.mapToGlobal(self.rect().center()), error, self, self.rect(), 5000)


def add_controls(section, module, parent):
    code = module.code

    def save(key, value):
        cfg.set(cfg.pronunciation, {**cfg.get(cfg.pronunciation), code: {**options(code), key: value}})

    section.addWidget(TitleLabel("Pronunciation", parent))
    section.addWidget(CaptionLabel(module.pronunciation.name, parent))
    for key, title, default in (("enabled", "Show Listen in previews and the dictionary", True),
                                ("slow", "Slow down synthesized speech", False),
                                ("recordings", "Prefer my local recordings when available", True)):
        box = CheckBox(title, parent)
        box.setChecked(options(code).get(key, default))
        box.toggled.connect(lambda value, k=key: save(k, value))
        section.addWidget(box)
    slider = Slider(Qt.Horizontal, parent)
    slider.setRange(0, 100)
    slider.setValue(options(code).get("volume", 65))
    label = CaptionLabel(f"Playback volume   {slider.value()}%", parent)
    slider.valueChanged.connect(lambda v: label.setText(f"Playback volume   {v}%"))
    slider.valueChanged.connect(lambda v: save("volume", v))
    section.addWidget(label)
    section.addWidget(slider)
    note = CaptionLabel("Manage the voice in Languages. For a recorded example, add a short 16-bit PCM WAV named "
                        + module.pronunciation.example + " to your recordings folder.", parent)
    note.setWordWrap(True)
    section.addWidget(note)

    def show_folder():
        folder = local_data_dir() / "recordings" / code
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    button = PushButton("Open recordings folder", parent)
    button.clicked.connect(show_folder)
    section.addWidget(button, 0, Qt.AlignLeft)
