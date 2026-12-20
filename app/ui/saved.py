"""Save actions shared by live captions, immersion and the dictionary."""
import sqlite3
from copy import copy
import re
from html import escape
from qfluentwidgets import isDarkTheme

from PySide6.QtCore import QBuffer, QIODevice, Qt, Slot, QTimer
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices, QtAudio
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QListWidget,
                               QMessageBox, QToolTip, QDialog, QFormLayout)
from PySide6.QtGui import QCursor
from qfluentwidgets import PushButton, SubtitleLabel, LineEdit, ComboBox, TextEdit, PrimaryPushButton, BodyLabel
from ..core import saved
from ..config import native
from .async_utils import run_async
from ..immersion.contracts import SourceLine


def example_html(row):
    """Use original character offsets before HTML escaping. Older saves lack offsets."""
    color = "#69dbff" if isDarkTheme() else "#0066ad"

    def marked(text, start, end):
        return (escape(text[:start]) + f'<b style="color:{color}">' +
                escape(text[start:end]) + '</b>' + escape(text[end:]))

    word, sentence = row["word"], row["sentence"]
    source = escape(sentence)
    translation = escape(row["translation"])
    header = ""
    extra = ""
    if word:
        start = row["word_start"]
        if start is None or not sentence.startswith(word, start):
            start = sentence.find(word)
        if start >= 0:
            source = marked(sentence, start, start + len(word))

        senses = row["meanings"].splitlines()
        # A sentence translation may paraphrase the word or omit it entirely.
        # Only emphasize a complete dictionary phrase that occurs verbatim.
        candidates = [v.strip() for sense in senses for v in sense.split(";") if v.strip()]
        for gloss in sorted(candidates, key=len, reverse=True):
            match = re.search(r"(?<!\w)" + re.escape(gloss) + r"(?!\w)", row["translation"], re.I)
            if match:
                translation = marked(row["translation"], *match.span())
                break
        header = f'<span style="font-size:22px;color:{color}"><b>{escape(word)}</b></span>'
        if senses:
            header += '<br><b>' + escape(senses[0]) + '</b>'
            if len(senses) > 1:
                extra = '<p>' + '<br>'.join(map(escape, senses[1:])) + '</p>'
        readings = " · ".join(v for v in (row["lemma"] if row["lemma"] != word else "",
                                          row["readings"]) if v)
        if readings:
            header += '<br>' + escape(readings)
    source = source.replace("\n", "<br>")
    translation = translation.replace("\n", "<br>")
    pair = f'<p><span style="font-size:19px">{source}</span>'
    if translation:
        pair += '<br>' + translation
    if "notes" in row.keys() and row["notes"]:
        extra += "<p><b>Notes</b><br>" + escape(row["notes"]).replace("\n", "<br>") + "</p>"
    return header + pair + '</p>' + extra + f'<small>{escape(row["language"])} · {escape(row["created"])} UTC</small>'


def bind_lines(browser, page, first, count):
    """Keep the exact source and clip with each displayed row, even during review."""
    browser.examples = []
    for i, line in enumerate(browser.lines[:count]):
        key = first + i
        source = SourceLine(getattr(line, "source", "") or line, page.modules.get(key))
        source.example = saved.Example(str(source), source.language or page.profile,
                                       page.translations.get(key, ""), page.clips.get(key, b""),
                                       page.timings.get(key, ()), page.live.captions.spans.get(key, (None,))[0])
        source.subtitle_context = getattr(page, "subtitle_context", {}).get(key)
        browser.examples.append(source.example)
        if getattr(line, "source", ""):
            # The displayed study line may also be in the rendering cache.
            browser.lines[i] = copy(line)
            browser.lines[i].source = source
        else:
            browser.lines[i] = source


def store(example, entry=None, audio=True):
    try:
        changed = saved.save(example, entry, audio)
    except (sqlite3.Error, OSError, ValueError):
        message = "Could not save. Check local storage."
    else:
        message = "Saved with audio" if audio and example.pcm else "Saved without audio"
        if not changed:
            message = "Already saved"
    QToolTip.showText(QCursor.pos(), message)


class SaveWord(PushButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.clicked.connect(self.save)
        self.bind(None, None)

    def bind(self, entry, text):
        self.example = getattr(text, "example", None)
        self.entry = entry
        self.setVisible(bool(entry and self.example))
        audio = self.example and self.example.pcm
        self.setText("Save word + sentence audio" if audio else "Save word + sentence")
        self.setToolTip("Save the definition and original sentence in Saved." +
                        (" Includes the recorded speech." if audio else " Audio unavailable."))

    def save(self):
        if self.example:
            store(self.example, self.entry)


class ExampleEditor(QDialog):
    def __init__(self, row, parent):
        super().__init__(parent)
        self.row = dict(row)
        self.setWindowTitle("Edit saved example")
        self.setObjectName("exampleEditor")
        background = "#252525" if isDarkTheme() else "#f7f7f7"
        self.setStyleSheet(f"QDialog#exampleEditor {{background:{background};}}")
        self.resize(540, 535 if row["word"] else 350)
        body = QVBoxLayout(self)
        body.addWidget(BodyLabel("Changes apply only to this example. The recording stays unchanged.", self))
        form = QFormLayout()
        body.addLayout(form, 1)
        self.fields = {}
        labels = [("word", "Word"), ("lemma", "Base form"), ("readings", "Readings"),
                  ("meanings", "Definitions"), ("sentence", "Sentence"),
                  ("translation", "Translation"), ("notes", "Notes")]
        for key, label in labels if row["word"] else labels[4:]:
            if key in ("meanings", "notes", "sentence", "translation"):
                field = TextEdit(self)
                field.setAcceptRichText(False)
                field.setPlainText(row[key])
                field.setMinimumHeight(62)
                if key == "meanings":
                    field.setPlaceholderText("One definition per line")
                elif key == "notes":
                    field.setPlaceholderText("What does this mean in this context?")
            else:
                field = LineEdit(self)
                field.setText(row[key])
            self.fields[key] = field
            form.addRow(BodyLabel(label, self), field)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = PushButton("Cancel", self)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = PrimaryPushButton("Save changes", self)
        save.clicked.connect(self.accept)
        buttons.addWidget(save)
        body.addLayout(buttons)

    def accept(self):
        values = {key: "" for key in ("word", "lemma", "readings", "meanings")}
        for key, field in self.fields.items():
            text = field.text() if isinstance(field, LineEdit) else field.toPlainText()
            values[key] = text.strip()
        try:
            saved.edit(self.row, values)
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Already saved", "Another entry already has this word and sentence.")
        except ValueError as exc:
            QMessageBox.warning(self, "Edit example", str(exc))
        except (OSError, sqlite3.Error):
            QMessageBox.warning(self, "Edit example", "Could not save your changes. Check local storage.")
        else:
            super().accept()


class SavedPage(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.watch = QTimer(self, interval=1500)
        self.watch.timeout.connect(self.check_saved)
        self.study = parent.immersion
        self.controller = parent.controller
        self.translating = False
        self.delay = QTimer(self, singleShot=True, interval=350)
        self.delay.timeout.connect(self.translate_missing)
        self.controller.modelState.connect(self.model_changed)
        self.current = None
        self.setObjectName("savedPage")
        self.sink = None
        self.rows = []
        from PySide6.QtWidgets import QStackedWidget
        from qfluentwidgets import SegmentedWidget
        from .exclusions import VocabularyManager
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 40, 26, 20)
        header = QHBoxLayout()
        header.addWidget(SubtitleLabel("Saved", self))
        self.tabs = SegmentedWidget(self)
        self.tabs.addItem("examples", "Examples")
        self.tabs.addItem("preferences", "Exclusions & Inclusions")
        self.tabs.setCurrentItem("examples")
        header.addWidget(self.tabs)
        header.addStretch()
        root.addLayout(header)
        self.pages = QStackedWidget(self)
        root.addWidget(self.pages)
        from .saved_dictionary import SavedExamples
        self.examples = SavedExamples(self)
        self.preferences = VocabularyManager(self.study, self.pages)
        self.pages.addWidget(self.examples)
        self.pages.addWidget(self.preferences)
        self.tabs.currentItemChanged.connect(self.switch_tab)
        body = QVBoxLayout(self.examples)
        body.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        body.addLayout(bar)
        self.search = LineEdit(self)
        self.search.setPlaceholderText("Search words, readings, definitions, sentences or notes")
        self.search.setClearButtonEnabled(True)
        bar.addWidget(self.search, 1)
        self.kind = ComboBox(self)
        self.kind.addItems(["All examples", "Words", "Sentences"])
        bar.addWidget(self.kind)
        self.refresh_button = PushButton("Refresh", self)
        self.refresh_button.setToolTip("Reload saved examples and audio from the shared library")
        self.refresh_button.clicked.connect(self.reload)
        bar.addWidget(self.refresh_button)
        self.listing = QListWidget(self)
        self.listing.setSelectionMode(QListWidget.ExtendedSelection)
        self.listing.setToolTip("Shift-click for a range · Ctrl-click to toggle individual cards · Ctrl+A for all visible")
        self.listing.setAlternatingRowColors(True)
        self.listing.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body.addWidget(self.listing, 2)
        self.detail = self.examples.detail
        self.examples.watch(self.listing)
        body.addWidget(self.detail, 3)
        from .anki_export import ExportBar
        self.anki = ExportBar(self, body)
        actions = QHBoxLayout()
        body.addLayout(actions)
        self.play = PushButton("Play sentence", self)
        self.delete = PushButton("Delete", self)
        actions.addWidget(self.play)
        self.word_play = PushButton("Play word", self)
        self.word_play.clicked.connect(self.play_word)
        self.adjust = PushButton("Word audio…", self)
        self.adjust.clicked.connect(self.adjust_audio)
        actions.addWidget(self.word_play)
        actions.addWidget(self.adjust)
        actions.addStretch()
        self.edit = PushButton("Edit", self)
        self.edit.clicked.connect(self.edit_current)
        actions.addWidget(self.edit)
        actions.addWidget(self.delete)
        self.play.clicked.connect(self.listen)
        self.delete.clicked.connect(self.remove)
        self.listing.currentRowChanged.connect(self.display)
        self.listing.itemSelectionChanged.connect(self.anki.enable)
        self.search.textChanged.connect(self.filter)
        self.kind.currentIndexChanged.connect(self.filter)

    def switch_tab(self, key):
        if key == "preferences":
            self.delay.stop()
            self.stop()
            self.pages.setCurrentWidget(self.preferences)
        else:
            self.pages.setCurrentWidget(self.examples)
            self.delay.start()

    def check_saved(self):
        try:
            stamp = (saved.local_data_dir() / "saved.sqlite3").stat().st_mtime_ns
        except OSError:
            return
        if stamp != self.saved_stamp and not self.translating and not self.sink:
            self.reload()

    def showEvent(self, event):
        super().showEvent(event)
        self.reload()
        self.watch.start()

    def hideEvent(self, event):
        self.watch.stop()
        self.delay.stop()
        self.stop()
        super().hideEvent(event)

    def reload(self):
        self.anki.refresh()
        self.saved_stamp = None
        try:
            self.rows = [dict(row) for row in saved.items()]
            self.saved_stamp = (saved.local_data_dir() / "saved.sqlite3").stat().st_mtime_ns
        except (OSError, sqlite3.Error):
            self.rows = []
            self.filter()
            self.detail.setPlainText("Could not open the saved examples database.")
            return
        self.filter()

    def filter(self, *_):
        query = self.search.text().strip().casefold()
        kind = self.kind.currentIndex()
        self.listing.clear()
        self.filtered = [r for r in self.rows if (not kind or kind == (1 if r["word"] else 2))
                         and any(query in v.casefold() for v in r.values() if isinstance(v, str))]
        self.listing.addItems([(r["word"] + "    ·    " if r["word"] else "") + r["sentence"]
                               for r in self.filtered])
        self.listing.setCurrentRow(0 if self.filtered else -1)
        if not self.filtered:
            self.display(-1)

    def display(self, index):
        self.examples.reset()
        self.stop()
        self.current = self.filtered[index] if index >= 0 else None
        r = self.current
        self.word_play.setVisible(bool(r and r["word"]))
        self.word_play.setEnabled(bool(r and r["word_size"]))
        self.adjust.setVisible(bool(r and r["word"]))
        self.adjust.setToolTip("Trim the recorded sentence or import a pronunciation WAV.")
        self.anki.enable()
        self.play.setEnabled(bool(r and r["size"]))
        self.play.setText("Play sentence" if r and r["size"] else "No audio saved")
        if not r:
            self.detail.setPlainText("No matches." if self.rows else
                "Save a word from its dictionary or right-click a completed caption to save a sentence.")
            return
        self.examples.show_entry(r)
        if self.examples.isVisible() and not r["manual_translation"] and not r["translation"] and r["size"] and not native.same_language(r["language"]):
            self.delay.start()

    def model_changed(self, state, *_):
        if state == "ready" and self.examples.isVisible():
            self.delay.start()

    def translate_missing(self):
        row = self.current
        if (not self.examples.isVisible() or self.translating or not row or row["translation"] or row["manual_translation"]
                or not row["size"] or native.same_language(row["language"])):
            return
        worker = self.controller.worker
        if self.controller.model_state != "ready" or not worker.backend or not native.supports(worker.model):
            self.examples.show_entry(row, "<p>Load Whisper Base or Large V3 for sentence translation.</p>")
            return
        backend = copy(worker.backend)
        language = row["language"] if row["language"] != "auto" else None
        self.translating = True
        self.examples.show_entry(row, "<p>Translating saved audio…</p>")

        def translate():
            import numpy as np
            pcm = saved.clip(row["id"])
            if not pcm:
                return ""
            audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
            result = native.translate(backend, audio, language).strip()
            if result and saved.remember_translation(row["id"], pcm, result, uid=row["entry_uid"]):
                return result
            return ""

        def done(result):
            self.translating = False
            if result:
                for item in self.rows:
                    if not item["manual_translation"] and item["entry_uid"] == row["entry_uid"] and item["sentence"] == row["sentence"]:
                        item["translation"] = result
                        item["revision"] += 1
            if self.current and self.current["entry_uid"] == row["entry_uid"]:
                note = "" if result else "<p>Translation unavailable. Reselect to retry.</p>"
                self.examples.show_entry(self.current, note)
            elif self.isVisible():
                self.delay.start()

        run_async(translate, done, self, lambda _: done(""))

    def stop(self):
        if self.sink:
            self.sink.stop()
            self.sink.deleteLater()
            self.sink = None
            self.buffer.close()
            self.active_button.setText(self.previous_label)

    def play_word(self):
        if self.sink:
            self.stop()
            return
        try:
            self.play_pcm(saved.word_clip(self.current["id"]), self.word_play)
        except (OSError, sqlite3.Error):
            self.reload()

    def adjust_audio(self):
        from .word_audio import WordAudio
        self.stop()
        try:
            editor = WordAudio(self.current, self)
            if editor.exec():
                index = self.listing.currentRow()
                self.reload()
                self.listing.setCurrentRow(index)
        except (OSError, sqlite3.Error):
            QMessageBox.warning(self, "Word audio", "Could not read the recording.")
        finally:
            self.stop()

    def listen(self):
        if self.sink:
            self.stop()
            return
        try:
            pcm = saved.clip(self.current["id"])
        except (OSError, sqlite3.Error):
            pcm = b""
        if not pcm:
            self.reload()
            return
        self.play_pcm(pcm, self.play)

    def play_pcm(self, pcm, button):
        self.stop()
        if not pcm:
            return
        fmt = QAudioFormat()
        fmt.setSampleRate(16000)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.Int16)
        self.buffer = QBuffer()
        self.buffer.setData(pcm)
        self.buffer.open(QIODevice.ReadOnly)
        device = QMediaDevices.defaultAudioOutput()
        if self.study.buffer.isChecked() and self.study.output.currentText():
            name = self.study.output.currentText()
            device = next((d for d in QMediaDevices.audioOutputs() if d.description() == name), None)
        if device is None or device.isNull():
            QToolTip.showText(QCursor.pos(), "Playback output unavailable. Check audio settings.")
            return
        self.sink = QAudioSink(device, fmt, self)
        self.sink.stateChanged.connect(self.finished, Qt.QueuedConnection)
        self.active_button = button
        self.previous_label = button.text()
        button.setText("Stop")
        self.sink.start(self.buffer)
        if self.sink.error() != QtAudio.Error.NoError:
            self.stop()
            QToolTip.showText(QCursor.pos(), "Could not play this audio on the selected output.")

    @Slot()
    def finished(self):
        # PySide 6.12 signals use a different enum than the sink's state() getter.
        if (self.sink and self.sender() == self.sink
                and self.sink.state() in (QtAudio.State.IdleState, QtAudio.State.StoppedState)):
            self.stop()

    def edit_current(self):
        if not self.current:
            return
        self.stop()
        key = self.current["id"]
        if ExampleEditor(self.current, self).exec():
            self.reload()
            for index, row in enumerate(self.filtered):
                if row["id"] == key:
                    self.listing.setCurrentRow(index)
                    break

    def remove(self):
        row = self.current
        if row and QMessageBox.question(self, "Delete example", "Delete this example and its saved audio?",
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            try:
                saved.remove(row["id"], row=row)
            except ValueError as exc:
                QMessageBox.warning(self, "Saved", str(exc))
            except (OSError, sqlite3.Error):
                QMessageBox.warning(self, "Saved", "Could not delete this example.")
            self.reload()

