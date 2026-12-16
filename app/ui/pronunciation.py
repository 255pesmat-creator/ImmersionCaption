"""Pack-provided readings, shared playback and per-language preferences."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QToolTip
from qfluentwidgets import CaptionLabel, CheckBox, PushButton, Slider, TitleLabel

from ..config import cfg
from ..immersion.languages import MODULES
from ..immersion.pack_store import component_folder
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
        if self.entry != entry and self.isEnabled():
            self.setText("▶  Listen")
        if self.entry != entry:
            self.setToolTip("")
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
        reasons = []
        def done(source):
            self.finish()
            if source and self.entry == entry:
                self.setText(f"▶  Listen · {source}")
                self.setToolTip(" ".join(reasons) if reasons else source)
        run_async(lambda: play(provider, entry, settings, output, reasons), done, self, self.finish)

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
    status = CaptionLabel(parent)
    status.setWordWrap(True)
    section.addWidget(status)
    download = PushButton("Pack downloads", parent)
    download.clicked.connect(lambda: parent.select("Pack downloads"))
    section.addWidget(download, 0, Qt.AlignLeft)
    info = CaptionLabel("Personal recordings play first, followed by native clips with the same reading. "
                        "The offline voice fills gaps. Hover over Listen after playback to see why.", parent)
    info.setWordWrap(True)
    section.addWidget(info)
    for key, title, default in (("enabled", "Show Listen in previews and the dictionary", True),
                                ("native", "Use native speakers before synthesized speech", True),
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
    note = CaptionLabel("For a recorded example, add a short 16-bit PCM WAV named "
                        + module.pronunciation.example + " to your recordings folder.", parent)
    note.setWordWrap(True)
    section.addWidget(note)

    def show_folder():
        folder = local_data_dir() / "recordings" / code
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    button = PushButton("Open recordings folder", parent)
    credits = PushButton("Native recording credits", parent)
    def show_credits():
        folder = component_folder(code, "recordings")
        if folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder / "CREDITS.txt")))
    credits.clicked.connect(show_credits)
    section.addWidget(credits, 0, Qt.AlignLeft)

    def refresh():
        library = component_folder(code, "recordings")
        voice = component_folder(code, module.pronunciation.component)
        status.setText("Native recordings • " + ("Available" if library else "Missing or disabled")
                       + "\n" + module.pronunciation.name + " • " + ("Available" if voice else "Missing or disabled"))
        credits.setVisible(bool(library and (library / "CREDITS.txt").is_file()))
    refresh()
    parent.downloads.changed.connect(refresh)
    for panel in parent.release_panels:
        panel.toggle.clicked.connect(refresh)
    button.clicked.connect(show_folder)
    section.addWidget(button, 0, Qt.AlignLeft)
