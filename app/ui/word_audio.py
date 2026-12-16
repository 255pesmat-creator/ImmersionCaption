"""Edit a short pronunciation without altering sentence audio."""
import sqlite3
import wave
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFileDialog, QVBoxLayout, QHBoxLayout, QMessageBox, QDoubleSpinBox
from qfluentwidgets import BodyLabel, PushButton, PrimaryPushButton, isDarkTheme
from ..audio.pronunciation import recording, recording_path, resolve_sample
from ..immersion.languages import MODULES
from .pronunciation import options
from .async_utils import run_async
from ..core import saved


class WordAudio(QDialog):
    def __init__(self, row, page):
        super().__init__(page)
        self.row = row
        self.page = page
        self.setWindowTitle("Word audio")
        self.setObjectName("wordAudio")
        self.setStyleSheet("QDialog#wordAudio {background:" + ("#252525" if isDarkTheme() else "#fafafa") + "}")
        layout = QVBoxLayout(self)
        label = BodyLabel(row["word"] + "   ·   " + row["sentence"], self)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        layout.addWidget(BodyLabel("Trim a clip up to 10 seconds or import a short 16-bit PCM WAV.", self))
        self.sentence = saved.clip(row["id"])
        current = saved.word_clip(row["id"])
        bar = QHBoxLayout()
        layout.addLayout(bar)
        use = PushButton("Use sentence", self)
        use.setEnabled(bool(self.sentence))
        use.clicked.connect(lambda: self.load(self.sentence, "Sentence"))
        bar.addWidget(use)
        pick = PushButton("Import WAV…", self)
        pick.clicked.connect(self.choose)
        bar.addWidget(pick)
        self.module = MODULES.get(row["language"])
        self.provider = getattr(self.module, "pronunciation", None)
        self.voice = PushButton("Use dictionary audio", self)
        self.voice.setVisible(bool(self.provider))
        self.voice.clicked.connect(self.dictionary)
        bar.addWidget(self.voice)
        self.personal = PushButton("Copy selection to personal pronunciations", self)
        self.personal.setVisible(bool(self.provider))
        self.personal.clicked.connect(self.promote)
        self.source = BodyLabel(self)
        layout.addWidget(self.source)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.start, self.end = QDoubleSpinBox(self), QDoubleSpinBox(self)
        for text, control in (("Start", self.start), ("End", self.end)):
            controls.addWidget(BodyLabel(text, self))
            control.setDecimals(3)
            control.setSingleStep(.025)
            control.setSuffix(" s")
            controls.addWidget(control)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        layout.addWidget(self.personal)
        self.preview = PushButton("Preview", self)
        self.preview.clicked.connect(self.listen)
        bar.addWidget(self.preview)
        clear = PushButton("Remove clip", self)
        clear.setEnabled(bool(current))
        clear.clicked.connect(self.remove)
        bar.addWidget(clear)
        cancel = PushButton("Cancel", self)
        cancel.clicked.connect(self.reject)
        bar.addWidget(cancel)
        self.apply = PrimaryPushButton("Save clip", self)
        self.apply.clicked.connect(self.commit)
        bar.addWidget(self.apply)
        offset = self.sentence.find(current) if current else -1
        if offset >= 0 and offset % 2 == 0:
            self.load(self.sentence, "Sentence")
            self.start.setValue(offset / 32000)
            self.end.setValue((offset + len(current)) / 32000)
        elif current:
            self.load(current, "Current word clip")
        else:
            self.load(self.sentence, "Sentence")

    def load(self, pcm, label):
        self.page.stop()
        self.pcm = pcm
        self.source.setText(f"{label} · {len(pcm)/32000:.3f} s" if pcm else "No sentence audio. Import a WAV to begin.")
        for spin in (self.start, self.end):
            spin.setMaximum(len(pcm) / 32000)
            spin.setEnabled(bool(pcm))
        self.start.setValue(0)
        self.end.setValue(min(10, self.end.maximum()))
        self.preview.setEnabled(bool(pcm))
        self.apply.setEnabled(bool(pcm))
        self.personal.setEnabled(bool(pcm))

    def entry(self):
        pos = self.row["word_start"]
        text = self.row["sentence"]
        if pos is None or not text.startswith(self.row["word"], pos):
            text, pos = self.row["word"], 0
        entry = self.module.lookup(text, pos)
        if not entry or entry.word != self.row["word"] or not self.provider.reading(entry):
            raise ValueError("No exact dictionary reading. You can still save a clip for this example.")
        return entry

    def dictionary(self):
        prefs = dict(options(self.row["language"]))
        self.voice.setEnabled(False)

        def sample():
            import numpy as np
            import soxr
            (audio, rate), source = resolve_sample(self.provider, self.entry(), prefs)
            if rate != 16000:
                audio = soxr.resample(audio, rate, 16000)
            return (np.clip(audio, -1, 1)*32767).astype("<i2").tobytes(), source

        def finish(result):
            self.voice.setEnabled(True)
            if self.isVisible():
                if isinstance(result, str):
                    QMessageBox.information(self, "Word audio", result)
                else:
                    self.load(*result)
        run_async(sample, finish, self, finish)

    def promote(self):
        pcm = self.selection()
        if not pcm:
            return
        try:
            entry = self.entry()
            path = recording_path(entry.language, entry.word, self.provider.reading(entry))
            if not path:
                raise ValueError("This spelling cannot be used as a recording filename.")
            if path.exists():
                raise ValueError("A personal recording already exists for this reading.")
            answer = QMessageBox.question(self, "Personal pronunciation",
                f"Save {path.name} for Listen across all captions? This separate copy remains if you delete the saved example.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f, wave.open(f, "wb") as out:
                out.setparams((1, 2, 16000, 0, "NONE", ""))
                out.writeframes(pcm)
            self.source.setText("Copied to personal pronunciations. Save clip to update this example.")
        except (OSError, ValueError, RuntimeError, sqlite3.Error, wave.Error) as exc:
            QMessageBox.warning(self, "Personal pronunciation", str(exc))

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Word recording", "", "WAV audio (*.wav)")
        if not path:
            return
        try:
            import numpy as np
            import soxr
            audio, rate = recording(path)
            if rate != 16000:
                audio = soxr.resample(audio, rate, 16000)
            self.load((np.clip(audio, -1, 1)*32767).astype("<i2").tobytes(), "Imported recording")
        except (ValueError, OSError, EOFError, wave.Error):
            QMessageBox.warning(self, "Word audio", "Choose a 16-bit PCM WAV up to 10 seconds long.")

    def selection(self):
        a, b = (2 * round(s.value()*16000) for s in (self.start, self.end))
        if not 1600 <= b-a <= 320000:
            QMessageBox.warning(self, "Word audio", "Set the end between 0.05 and 10 seconds after the start.")
            return None
        return self.pcm[a:b]

    def listen(self):
        if self.page.sink:
            self.page.stop()
            return
        pcm = self.selection()
        if pcm:
            self.page.play_pcm(pcm, self.preview)

    def remove(self):
        if QMessageBox.question(self, "Word audio", "Remove this word clip and keep the sentence?") == QMessageBox.Yes:
            self.write(b"")

    def commit(self):
        pcm = self.selection()
        if pcm:
            self.write(pcm)

    def write(self, pcm):
        try:
            saved.set_word_audio(self.row, pcm)
        except (ValueError, OSError, sqlite3.Error) as error:
            QMessageBox.warning(self, "Word audio", str(error))
        else:
            self.accept()

