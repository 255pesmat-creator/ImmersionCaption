"""Study-only presentation. Source captions and history are never rewritten."""

from PySide6.QtCore import Qt, Signal, QTimer
import sqlite3
from ..core.word_preferences import WordStore
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (Action, RoundMenu, PrimaryPushButton, CaptionLabel, CheckBox, ComboBox, FluentIcon, PushButton, SimpleCardWidget,
                            Slider, TitleLabel, TogglePushButton, qconfig)

from ..config import cfg, native
from ..audio.monitor import Route, available_outputs
from ..immersion.contracts import SourceLine, StudyLine
from ..immersion.languages import MODULES, analyze, resolve
from .async_utils import run_async
from .caption_model import StudyFeeds
from .workspace import Workspace
from .quick_toggles import QuickToggles
from .playback import PlaybackStrip


class ImmersionPage(QWidget):
    settingsRequested = Signal(str)
    voiceRequested = Signal(str, str)
    englishChanged = Signal(bool)
    translationRequested = Signal(object)

    def __init__(self, live, parent=None):
        super().__init__(parent)
        self.setObjectName("immersionPage")
        self.word_store = None
        try:
            self.word_store = WordStore()
            cfg.set(cfg.exclusions, self.word_store.words, save=False)
        except (OSError, sqlite3.Error, ValueError, AttributeError):
            self.setToolTip("Shared vocabulary unavailable. Using local preferences.")
        self.live = live
        self.profile = live.selected_language() or "auto"
        self.generation = 0
        self.modules = {}
        self.active = False
        self.reveal = False
        self.preload_translation = False
        self.translation_shortcut = False
        self.requested_clip = None
        self.failed_clip = None
        self.supported = True
        self.busy = False
        self.pending = {}
        self.words = {}
        self.timings = {}
        self.clips = {}
        self.clip_bytes = 0
        self.translations = {}
        self.subtitle_context = {}
        self.rendered = {}
        self.selections = {}
        self.density_used = None
        self.offset = 0
        self.problem = ""
        self.display = StudyFeeds(self)
        self.overlay = StudyFeeds(self)
        self.preview = None
        self.preview_busy = False
        root = QVBoxLayout(self)
        root.setContentsMargins(7, 14, 16, 12)
        root.setSpacing(8)
        heading = QHBoxLayout()
        heading.setContentsMargins(15, 0, 0, 0)
        self.heading_title = TitleLabel(self.tr("Immersion"), self)
        self.heading_title.setMaximumWidth(160)
        heading.addWidget(self.heading_title)
        heading.addStretch()
        self.buffer = TogglePushButton(self.tr("Buffered audio"), self)
        self.buffer.hide()
        self.back = PushButton(self.tr("Live captions"), self)
        self.back.hide()
        root.addLayout(heading)

        self.sync_seconds = 9
        self.sync_warning = ""
        self.routing = QWidget(self)
        route_row = QGridLayout(self.routing)
        route_row.setContentsMargins(0, 0, 0, 0)
        route_row.addWidget(CaptionLabel(self.tr("CABLE Output →"), self.routing), 0, 0)
        self.output = ComboBox(self.routing)
        self.output.setMinimumWidth(200)
        route_row.addWidget(self.output, 0, 1, 1, 3)
        self.delay = ComboBox(self.routing)
        self.lead = ComboBox(self.routing)
        for label, widget, values, default in (
            (self.tr("Delay"), self.delay, range(0, 5001, 500), 2000),
            (self.tr("Caption lead"), self.lead, range(0, 1001, 100), 300),
        ):
            col = 0 if widget is self.delay else 2
            route_row.addWidget(CaptionLabel(label, self.routing), 1, col)
            for value in values:
                widget.addItem(f"{value / 1000:.1f} s", userData=value)
                if value == default:
                    widget.setCurrentIndex(widget.count() - 1)
            route_row.addWidget(widget, 1, col + 1)
        self.sync = CheckBox(self.tr("Synchronized"), self.routing)
        self.sync.setToolTip(self.tr("9–12 s calibrated audio buffer, up to 7 s per phrase. Show only completed captions."))
        self.sync.toggled.connect(self._sync_changed)
        route_row.addWidget(self.sync, 2, 0, 1, 2)
        help_button = PushButton(self.tr("VB-CABLE setup"), self.routing)
        help_button.clicked.connect(self._cable_help)
        route_row.addWidget(help_button, 2, 2, 1, 2)
        self.routing.hide()
        self.auto_route = CheckBox(self.tr("Switch Windows audio to VB-CABLE on Start and restore on Stop or exit"), self)
        self.auto_route.setChecked(cfg.get(cfg.autoRoute))
        self.auto_route.setToolTip(self.tr("Affects all apps using the Windows default playback device. Microphones stay unchanged."))
        self.auto_route.hide()
        self.buffer.toggled.connect(self._buffer_changed)

        card = SimpleCardWidget(self)
        body = QVBoxLayout(card)
        body.setContentsMargins(10, 9, 10, 8)
        body.setSpacing(7)
        tools = QHBoxLayout()
        self.quick_start = PrimaryPushButton(self.tr("Start"), card)
        self.quick_start.clicked.connect(live.start_btn.click)
        self.quick_start.hide()
        tools.addWidget(self.quick_start)
        self.options = {}
        for title, item in [(self.tr("Original"), cfg.studyOriginal), (self.tr("Immersion"), cfg.studyMixed),
                            (self.tr(native.name), cfg.studyEnglish)]:
            button = TogglePushButton(title, card)
            button.setChecked(cfg.get(item))
            self.options[button] = item
            button.hide()
        self.original, self.mixed, self.english = self.options
        self.english.setToolTip(self.tr("Requests continuous translation even in On demand. Whisper may increase CPU/GPU use and delay captions."))
        if not any(b.isChecked() for b in self.options):
            self.mixed.setChecked(True)
        for button in self.options:
            button.toggled.connect(self._options_changed)
        tools.addSpacing(10)
        self.amount = CaptionLabel(card)
        self.slider = Slider(Qt.Horizontal, card)
        self.slider.setRange(0, 100)
        self.slider.setMinimumWidth(100)
        self.slider.setToolTip(self.tr("Density and feed choices are saved per language. Up to 50%, repeated hints wait 3, 6, then 10 captions. "
                                       "Above 50%, add more help with repeated words and complete expressions."))
        self.slider.setValue(cfg.get(cfg.density))
        self.slider.valueChanged.connect(self._density)
        tools.addWidget(self.amount)
        tools.addWidget(self.slider, 1)
        tools.addSpacing(10)
        self.freeze = TogglePushButton(FluentIcon.PAUSE_BOLD, self.tr("Freeze text"), card)
        tools.addWidget(self.freeze)
        self.compact = TogglePushButton(self.tr("Compact"), self)
        self.compact.setToolTip(self.tr("Hide setup controls and use a smaller workspace"))
        self.compact.toggled.connect(self.compact_changed)
        self.media = None
        self.playback = PlaybackStrip(self)
        self.workspace = Workspace(self)
        self.compact.hide()
        self.workspace.summary.hide()
        self.workspace.picker.hide()
        self.workspace.edit_button.hide()
        self.workspace.edit_button.toggled.connect(self.workspace.edit_button.setVisible)
        self.open_file = PushButton("Open file…", self)
        self.open_file.setToolTip("Choose a local audio or video file, then press Play or Start")
        heading.addWidget(self.open_file)
        self.layout_button = PushButton(self)
        self.layout_button.clicked.connect(self.layout_menu)
        self.preferences = PushButton(FluentIcon.SETTING, self.tr("Settings"), self)
        self.preferences.clicked.connect(lambda: self.settingsRequested.emit("General"))
        heading.addWidget(self.workspace.edit_button)
        heading.addWidget(self.layout_button)
        heading.addWidget(self.preferences)
        tools.removeWidget(self.freeze)
        tools.insertWidget(1, self.freeze)
        self.audio_status = PushButton(self)
        self.audio_status.clicked.connect(lambda: self.settingsRequested.emit("Audio"))
        tools.addWidget(self.audio_status)
        self.workspace.refresh_picker()
        body.addWidget(self.workspace, 1)
        body.addLayout(tools)
        self.hint = CaptionLabel("", card)
        self.hint.setWordWrap(True)
        body.addWidget(self.hint)
        row = QHBoxLayout()
        row.setSpacing(7)
        self.quick = QuickToggles(self)
        row.addWidget(self.quick)
        row.addWidget(card, 1)
        root.addLayout(row, 1)
        cfg.annotations.valueChanged.connect(self.workspace.draw)
        self.freeze.toggled.connect(self._freeze)
        self.auto_route.toggled.connect(self._auto_changed)
        live.captions.changed.connect(self.refresh)
        qconfig.themeChanged.connect(self._style)
        for item in (cfg.captionFont, cfg.captionFontSize, cfg.finalColor, cfg.partialColor):
            item.valueChanged.connect(self._style)
        self._style()
        self.load_profile(self.profile)
        self.delay.setCurrentIndex(round(cfg.get(cfg.delayMs) / 500))
        self.lead.setCurrentIndex(round(cfg.get(cfg.leadMs) / 100))
        self.delay.currentIndexChanged.connect(self._save_delay)
        self.lead.currentIndexChanged.connect(lambda index: cfg.set(cfg.leadMs, index * 100) if index >= 0 else None)
        self.output.currentIndexChanged.connect(self._save_output)
        self.sync.setChecked(cfg.get(cfg.synchronized))
        self.buffer.setChecked(cfg.get(cfg.buffered))
        self.live.languageChanged.connect(self.load_profile)

        self.word_timer = QTimer(self)
        self.word_timer.timeout.connect(self.sync_words)
        if self.word_store:
            self.word_timer.start(1200)

    def sync_words(self):
        try:
            if self.word_store.refresh():
                self.apply_words()
        except sqlite3.Error:
            return  # Retry on the next tick if another process is writing.

    def apply_words(self):
        old = cfg.get(cfg.exclusions)
        new = self.word_store.words
        cfg.set(cfg.exclusions, new, save=False)
        for code in old.keys() | new.keys():
            if old.get(code) != new.get(code):
                self.reselect(code)
        self.workspace.draw()

    def compact_changed(self, compact):
        if compact:
            self.workspace.edit_button.setChecked(False)
        self.compact.setText(self.tr("Expand") if compact else self.tr("Compact"))
        self.hint.setVisible(not compact and self.workspace.current != "Video")
        self.quick_start.show()
        self.quick_start.setText(self.live.start_btn.text())
        if self.live.controls.parentWidget() is self:
            self.live.controls.hide()
            self.live.status.setVisible(not compact)

    def layout_menu(self):
        menu = RoundMenu(parent=self)
        menu.closedSignal.connect(menu.deleteLater)
        for index, name in enumerate(self.workspace.names):
            action = Action(name, menu)
            action.setCheckable(True)
            action.setChecked(name == self.workspace.current)
            action.triggered.connect(lambda _, i=index: self.workspace.choose(i))
            menu.addAction(action)
        menu.addSeparator()
        video = self.workspace.panels["video"]
        if self.file_selected and self.workspace.current == "Minimal" and self.media.player.hasVideo():
            action = Action("Show video", menu)
            action.setCheckable(True)
            action.setChecked("video" in self.workspace.media_keys)
            action.triggered.connect(lambda on: self.workspace.toggle("video", on))
            menu.addAction(action)
        if self.file_selected and video.isVisible():
            action = Action("Dock video" if video.isFloating() else "Detach video", menu)
            action.triggered.connect(video.flip)
            menu.addAction(action)
        transport = self.workspace.panels["transport"]
        if self.file_selected and self.workspace.video_layout and video.isVisible():
            action = Action("Separate playback panel", menu)
            action.setCheckable(True)
            action.setChecked("transport" in self.workspace.media_keys)
            action.triggered.connect(lambda on: self.workspace.toggle("transport", on))
            menu.addAction(action)
        if self.file_selected and transport.isVisible():
            action = Action("Dock controls" if transport.isFloating() else "Detach controls", menu)
            action.triggered.connect(transport.flip)
            menu.addAction(action)
        for label, button in (
            ("Finish editing" if self.workspace.editing else "Edit layout and modules", self.workspace.edit_button),
            ("Expand window" if self.compact.isChecked() else "Compact window", self.compact),
            ("Live captions", self.back),
        ):
            action = Action(label, menu)
            action.triggered.connect(button.click)
            menu.addAction(action)
        menu.exec(self.layout_button.mapToGlobal(self.layout_button.rect().bottomLeft()))

    def _save_delay(self, index):
        if not self.sync.isChecked() and 0 <= index <= 10:
            cfg.set(cfg.delayMs, index * 500)

    def _save_output(self, index):
        if index >= 0 and self.output.currentText():
            cfg.set(cfg.outputName, self.output.currentText())

    def _save_profile(self):
        profiles = dict(cfg.get(cfg.languageProfiles))
        profiles[self.profile] = dict(density=self.slider.value(), original=self.original.isChecked(),
                                      mixed=self.mixed.isChecked(), english=self.english.isChecked())
        cfg.set(cfg.languageProfiles, profiles)

    def load_profile(self, code):
        if self.density_used is not None and self.profile == (code or "auto"):
            return
        self.workspace.persist()
        self.profile = code or "auto"
        self.quick.set_profile(self.profile)
        self.generation += 1
        self.preview = None
        self.problem = ""
        self.offset = 0
        for cache in (self.modules, self.words, self.pending, self.selections, self.rendered):
            cache.clear()
        # The old global values seed new profiles, preserving 0.8.0 preferences.
        values = cfg.get(cfg.languageProfiles).get(self.profile, {})
        if not isinstance(values, dict):
            values = {}
        density = values.get("density")
        if type(density) is not int or not 0 <= density <= 100:
            density = cfg.get(cfg.density)
        flags = []
        for name, item in zip(("original", "mixed", "english"), self.options.values()):
            flag = values.get(name)
            flags.append(flag if isinstance(flag, bool) else cfg.get(item))
        if not any(flags):
            flags[1] = True
        for button, flag in zip(self.options, flags):
            button.blockSignals(True)
            button.setChecked(flag)
            button.blockSignals(False)
        self.slider.blockSignals(True)
        self.slider.setValue(density)
        self.slider.blockSignals(False)
        self.workspace.restore_profile(self.profile)
        self._density(density)
        self.englishChanged.emit(self.active and self.wants_translation and self.supported)

    def _cable_help(self):
        from qfluentwidgets import MessageBox
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        box = MessageBox(self.tr("Set up buffered audio"), self.tr(
            "1. Install VB-CABLE from VB-Audio if missing. Restart Windows if prompted.\n\n"
            "2. Set CABLE Input, CABLE Output and your headphones to 48 kHz stereo. "
            "Leave Windows Listen to this device off.\n\n"
            "3. Choose your headphones here. Enable automatic switching or send your audio app "
            "to CABLE Input manually.\n\n"
            "4. Enable Synchronized, then press Play or Start. Stop restores automatic routing. "
            "After connecting a device, toggle Buffered audio to refresh the list."), self.window())
        box.yesButton.setText(self.tr("Open VB-Audio"))
        box.cancelButton.setText(self.tr("Close"))
        if box.exec():
            QDesktopServices.openUrl(QUrl("https://vb-audio.com/Cable/"))

    def set_calibration(self, seconds, warning=""):
        self.sync_seconds = seconds
        self.sync_warning = warning
        if self.sync.isChecked():
            self.delay.setItemText(self.delay.count() - 1, f"{seconds:.1f} s")
        self.refresh()

    def _sync_changed(self, enabled):
        cfg.set(cfg.synchronized, enabled)
        if enabled:
            self._manual_delay = self.delay.currentIndex()
            self.delay.addItem(f"{self.sync_seconds:.1f} s", userData=self.sync_seconds * 1000)
            self.delay.setCurrentIndex(self.delay.count() - 1)
        else:
            self.delay.setCurrentIndex(self._manual_delay)
            self.delay.removeItem(self.delay.count() - 1)
        self.delay.setEnabled(not enabled)
        self.refresh()

    def _auto_changed(self, checked):
        cfg.set(cfg.autoRoute, checked)
        self.refresh()

    def set_session_buffer(self, enabled):
        """Reflect an already running session without replacing the next Start preference."""
        if self.buffer.isChecked() != enabled:
            self.buffer.blockSignals(True)
            self.buffer.setChecked(enabled)
            self.buffer.blockSignals(False)
            self._buffer_changed(enabled, persist=False)

    def _buffer_changed(self, enabled, persist=True):
        self.routing.setVisible(enabled)
        self.auto_route.setVisible(enabled)
        if persist:
            cfg.set(cfg.buffered, enabled)
        if self.active:
            self.live.source_btn.setVisible(not enabled)
        if enabled:
            saved = cfg.get(cfg.outputName)
            self.output.blockSignals(True)
            self.output.clear()
            self.output.setPlaceholderText(self.tr("Select playback device"))
            try:
                names = available_outputs()
                for name in names:
                    self.output.addItem(name)
                if saved:
                    self.output.setCurrentIndex(names.index(saved) if saved in names else -1)
                elif names:
                    self.output.setCurrentIndex(0)
                    self._save_output(0)
            except Exception as exc:
                self.output.setToolTip(str(exc))
            finally:
                self.output.blockSignals(False)
        self.refresh()

    @property
    def file_selected(self):
        return bool(self.media and self.media.path)

    def route(self):
        if self.active and self.file_selected:
            return self.media.begin()
        if self.active and self.buffer.isChecked():
            if self.output.currentIndex() < 0:
                raise ValueError(self.tr("Select a connected playback device before starting."))
            return Route(self.output.currentText(), self.delay.currentData(), self.lead.currentData(),
                         self.auto_route.isChecked(), synchronized=self.sync.isChecked(),
                         sync_seconds=self.sync_seconds, history_seconds=cfg.get(cfg.replaySeconds))
        return None

    def _style(self, *_):
        self.workspace.theme()

    def _density(self, value):
        if self.density_used != value:
            self.density_used = value
            self.selections.clear()
            self.rendered.clear()
        self._save_profile()
        self.amount.setText(self.tr("Density {n}%").format(n=value))
        self.refresh()

    @property
    def wants_translation(self):
        return self.english.isChecked() or self.preload_translation

    def set_reveal(self, enabled):
        if enabled != self.reveal:
            self.reveal = enabled
            self.workspace.request += 1
            self.workspace.reset_previews()
            self.failed_clip = None
            self._request_visible()
            self.workspace.draw()

    def _request_visible(self):
        # The key follows review, freeze and the playback clock, never the decoder's read-ahead.
        if (not self.active or not self.reveal or self.requested_clip is not None
                or self.busy or not self.supported):
            return
        key = getattr(self.display, "latest", 0)
        if not self._current(key) or self.translations.get(key) or key == self.failed_clip:
            return
        clip = self.clips.get(key)
        if not clip:
            return
        language = self.modules.get(key) or self.profile
        if native.same_language(language):
            source = self.live.captions
            self.translations[key] = source.finals[key - source.final_count - 1]
            return
        self.requested_clip = dict(key=key, clip=clip, generation=self.generation,
                                   language="" if language == "auto" else language)
        self.translationRequested.emit(self.requested_clip)

    def receive_translation(self, ticket, result):
        if ticket is not self.requested_clip:
            return
        self.requested_clip = None
        key = ticket["key"]
        if (ticket["generation"] == self.generation and self._current(key)
                and self.clips.get(key) is ticket["clip"] and not self.translations.get(key)):
            if result.strip():
                self.translations[key] = result.strip()
            else:
                self.failed_clip = key
        self.refresh()
        if self.freeze.isChecked():
            self.workspace.draw()

    def _options_changed(self, _):
        if not any(b.isChecked() for b in self.options):
            self.sender().setChecked(True)
            return
        self._save_profile()
        self.workspace.reconcile()
        self.problem = ""
        self.englishChanged.emit(self.active and self.wants_translation and self.supported)
        self.refresh()

    def activate(self, active, supported=True):
        if self.file_selected and self.media.source and self.media.tracks:
            supported = supported or self.media.tracks.has_translation or self.media.tracks.language == native.code
        self.active, self.supported = active, supported
        if not active:
            self.reveal = False
        self.englishChanged.emit(active and self.wants_translation and supported)
        self.refresh()

    def _freeze(self, held):
        self.freeze.setText(self.tr("Unfreeze text") if held else self.tr("Freeze text"))
        self.refresh()

    def _module(self, key, text):
        if key in self.modules:
            return resolve(self.modules[key], text) if self.modules[key] else None
        return resolve(self.profile, text)

    def _preview_line(self, key, text):
        """Only one provisional lookup at a time. A completion schedules the latest revision."""
        module = self._module(key, text)
        if not (self.active and text and self.slider.value() and not self.problem and module):
            return text
        previous, entries = "", []
        if self.preview and self.preview[0] == key:
            _, previous, entries = self.preview
        if previous != text and not self.preview_busy:
            self.preview_busy = True
            generation = self.generation

            def done(result):
                self.preview_busy = False
                current = self.live.captions
                if generation == self.generation and current.final_count + 1 == key and current.partial.startswith(text):
                    self.preview = (key, text, result)
                self.refresh()

            def failed(_):
                self.preview_busy = False
                if generation == self.generation:
                    self.problem = self.tr("Dictionary unavailable. Showing original captions.")
                self.refresh()

            run_async(lambda: analyze(text, module.code), done, self, failed)
        if previous == text:
            return self._select(key, text, entries, self.offset)
        return module.carry(text, self.selections.get(key))

    @staticmethod
    def _eligible(module, entries):
        if hasattr(module, "word_key"):
            hidden = cfg.get(cfg.exclusions).get(module.code, {})
            if hidden:
                entries = [e for e in entries if not hidden.get(module.word_key(e[0]), 0) & 1]
        if not getattr(module, "vocabulary_choices", None):
            return entries
        return module.filter_entries(entries, cfg.get(cfg.vocabulary).get(module.code))

    def _store_entries(self, key, module, entries):
        # Retain the raw analysis so a filter change requires no new dictionary queries.
        self.words[key] = (self.offset, entries)
        self.offset += getattr(module, "density_units", len)(self._eligible(module, entries))

    def set_vocabulary(self, code, choice):
        cfg.set(cfg.vocabulary, {**cfg.get(cfg.vocabulary), code: choice})
        self.reselect(code)

    def set_exclusion(self, code, key, mask, fields=7):
        if self.word_store:
            try:
                self.word_store.update(code, key, mask, fields)
                self.apply_words()
            except sqlite3.Error:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(self, "Word preferences", "Could not save the change. Please try again.")
            return
        saved = dict(cfg.get(cfg.exclusions))
        words = dict(saved.get(code, {}))
        before = words.get(key, 0)
        if key is None:
            words.clear()
        elif mask:
            words[key] = mask
        else:
            words.pop(key, None)
        if words:
            saved[code] = words
        else:
            saved.pop(code, None)
        cfg.set(cfg.exclusions, saved)
        if key is None or (before ^ mask) & (1 | 4):
            self.reselect(code)
        self.workspace.draw()

    def reselect(self, code):
        if self.profile not in ("auto", code):
            return
        self.offset = 0
        self.selections.clear()
        self.rendered.clear()
        source = self.live.captions
        for key in sorted(self.words):
            if self._current(key):
                text = source.finals[key - source.final_count - 1]
                self._store_entries(key, self._module(key, text), self.words[key][1])
        self.refresh()

    def _select(self, key, text, entries, offset, english=""):
        module = self._module(key, text)
        if not module:
            return text
        history = {n: line for n, line in self.selections.items()
                   if self.modules.get(n, module.code) == module.code}
        eligible = self._eligible(module, entries)
        options = {}
        if getattr(module, "supports_priority", False):
            flags = cfg.get(cfg.exclusions).get(module.code, {})
            if flags:
                options["preferred"] = {word for token, _ in eligible
                                        if flags.get(word := module.word_key(token), 0) & 4}
        line = module.render(text, eligible, self.slider.value(), offset, english, history, key, **options)
        self.selections[key] = line
        return line

    def _lookup(self, key, text):
        if key in self.words or key in self.pending or len(self.pending) >= 3 or self.problem:
            return
        module = self._module(key, text)
        if not module:
            return
        generation = self.generation
        self.pending[key] = None

        def commit(entries):
            # Advance density only once per final, in speech order even if workers race.
            self.pending[key] = (module, entries)
            while self.pending:
                first = next(iter(self.pending))
                if self.pending[first] is None:
                    break
                provider, result = self.pending.pop(first)
                if self._current(first):
                    self._store_entries(first, provider, result)

        if self.preview and self.preview[:2] == (key, text):
            commit(self.preview[2])
            return

        def done(entries):
            if generation == self.generation and key in self.pending:
                commit(entries)
                self.refresh()

        def failed(_):
            if generation != self.generation or key not in self.pending:
                return
            commit([])
            self.problem = self.tr("Dictionary unavailable. Showing original captions.")
            self.refresh()

        run_async(lambda: analyze(text, module.code), done, self, failed)

    def _current(self, key):
        source = self.live.captions
        return source.final_count - len(source.finals) < key <= source.final_count

    def translate_audio(self, backend, audio, language, text):
        source = self.live.captions
        if not (self.active and self.wants_translation and self.supported and source.finals
                and source.finals[-1] == text):
            return
        self.prepare_english(backend, audio, language, {"key": source.final_count})

    def stage_phrase(self, ticket):
        """Populate both feeds before the source caption triggers a redraw."""
        key = self.live.captions.final_count + 1
        if ticket.get("clip"):
            self.clip_bytes -= len(self.clips.pop(key, b""))
            self.clips[key] = ticket["clip"]
            self.clip_bytes += len(ticket["clip"])
            while self.clip_bytes > 8 * 1024 * 1024:
                self.clip_bytes -= len(self.clips.pop(next(iter(self.clips))))
        if ticket.get("timings"):
            self.timings[key] = ticket["timings"]
        if "subtitle_context" in ticket:
            self.subtitle_context[key] = ticket["subtitle_context"]
        if "text" in ticket:
            self.translations[key] = ticket["text"]
        if "language" in ticket:
            self.modules[key] = ticket["language"]
        if "entries" in ticket:
            entries = ticket["entries"]
            self._store_entries(key, MODULES.get(ticket.get("language") or self.profile), entries)

    def present_english(self, ticket):
        """Bind the result to the caption only once its playback deadline arrives."""
        ticket["key"] = self.live.captions.final_count
        if ticket.get("original") and self.live.captions.finals:
            ticket["text"] = self.live.captions.finals[-1]
        if "text" in ticket and self._current(ticket["key"]):
            self.translations[ticket["key"]] = ticket["text"]
            self.refresh()

    def prepare_english(self, backend, audio, language, ticket):
        if not (self.active and self.wants_translation and self.supported):
            return
        if native.same_language(language):
            if "key" in ticket:
                self.translations[ticket["key"]] = self.live.captions.finals[-1]
                self.refresh()
            else:
                ticket["original"] = True
            return
        if self.busy:
            return  # Never queue a backlog of audio.
        self.busy = True
        self.refresh()

        def done(result):
            self.busy = False
            ticket["text"] = result
            if "key" in ticket and self._current(ticket["key"]):
                self.translations[ticket["key"]] = result
            self.refresh()

        run_async(lambda: native.translate(backend, audio, language),
                  done, self, lambda _: done(""))

    def refresh(self):
        source = self.live.captions
        has_text = bool(source.finals or source.partial)
        if not has_text:
            self.preview = None
            self.pending.clear()
            self.modules.clear()
            self.workspace.definition = None
            self.words.clear()
            self.timings.clear()
            self.clips.clear()
            self.clip_bytes = 0
            self.translations.clear()
            self.subtitle_context.clear()
            self.offset = 0
            self.selections.clear()
            self.rendered.clear()
            self.freeze.setChecked(False)
        self.freeze.setEnabled(has_text)
        specialized = self.profile == "auto" or self.profile in MODULES
        self.slider.setEnabled(self.mixed.isChecked() and specialized)
        show_en = self.english.isChecked() and self.supported
        if self.freeze.isChecked():
            hint = self.tr("Text frozen. The overlay continues updating.")
        elif self.english.isChecked() and not self.supported:
            hint = self.tr(f"This model does not support {native.name} translation. Choose Whisper Base or Large V3.")
        elif self.problem:
            hint = self.problem
        elif self.buffer.isChecked() and not self.output.count():
            hint = self.tr("Open Settings → Audio for VB-CABLE and 48 kHz stereo instructions, then toggle Buffered audio again.")
        elif self.buffer.isChecked() and self.output.currentIndex() < 0:
            hint = self.tr("Saved playback device unavailable. Select a connected output.")
        elif self.buffer.isChecked() and self.auto_route.isChecked():
            hint = self.tr("Apps using the Windows default output will be delayed. Stop to restore playback.")
        elif self.buffer.isChecked():
            hint = self.tr("Manual routing: select CABLE Input in your audio app and restore its output afterward.")
        elif show_en:
            hint = self.tr("Translating…") if self.busy else self.tr(f"{native.name} updates after each completed phrase.")
        else:
            hint = (self.tr("Highlighted words are suggested meanings.") if specialized else
                    self.tr(f"No inline dictionary for this language. Original captions and {native.name} are available."))
        if self.buffer.isChecked() and self.sync.isChecked():
            hint = (self.sync_warning + self.tr("Synchronized • {n} s target • 7 s maximum phrase. ")
                    .format(n=self.sync_seconds) + hint)
        self.hint.setText(hint)
        audio = "Live"
        if self.buffer.isChecked():
            audio = f"Synced · {self.sync_seconds:g} s target" if self.sync.isChecked() else "Buffered"
        if self.file_selected:
            audio = "Local file"
            hint = ("File playback follows completed captions. Seeking prepares a new buffer." if self.media.source
                    else "Press Play or Start to begin. No virtual cable is needed.")
            if self.media.source and self.media.tracks:
                audio = "Embedded subtitles" if self.media.tracks.embedded >= 0 else "External subtitles"
                if self.media.tracks.has_source:
                    hint = "Timed subtitles · Word timing estimated from audio and text."
                else:
                    audio = "Whisper"
                    hint = "Speech recognition with timed translations."
                if self.media.tracks.has_translation:
                    audio += f" + {native.name} subtitles"
            self.hint.setText(hint)
        self.audio_status.setText(audio)
        self.audio_status.setToolTip("Audio settings · " + hint)
        for n in list(self.modules):
            if n <= source.final_count - len(source.finals):
                del self.modules[n]
        for cache in (self.timings, self.words, self.translations, self.subtitle_context, self.rendered):
            for key in list(cache):
                if not self._current(key):
                    del cache[key]
        for key in list(self.selections):
            if not self._current(key) and not (source.partial and key == source.final_count + 1):
                del self.selections[key]
        mixed_lines, english_lines = [], []
        visible, provisional, latest = source.visible()
        texts = visible[-20:]
        for i, text in enumerate(texts):
            key = latest - len(texts) + 1 + i
            if key in self.modules:
                text = SourceLine(text, self.modules[key])
                texts[i] = text
            english = self.translations.get(key, "")
            if self.mixed.isChecked():
                if self.active and self.slider.value() and key == source.final_count:
                    self._lookup(key, text)
                offset, entries = self.words.get(key, (0, []))
                context = self.subtitle_context.get(key, english)
                signature = (self.slider.value(), context, len(entries))
                if key not in self.rendered or self.rendered[key][0] != signature:
                    module = self._module(key, text)
                    if key in self.words:
                        line = self._select(key, text, entries, offset, context)
                    elif module:
                        line = module.carry(text, self.selections.get(key))
                    else:
                        line = text
                    self.rendered[key] = (signature, line)
                mixed = self.rendered[key][1]
                if isinstance(mixed, StudyLine):
                    mixed.source = text
                elif mixed == text:
                    mixed = text
                mixed_lines.append(mixed)
            if show_en and english:
                english_lines.append(english)
        partial = self._preview_line(source.final_count + 1, provisional) if self.mixed.isChecked() else ""
        for model in (self.overlay, self.display):
            if model is self.display and self.freeze.isChecked():
                continue
            feeds = []
            if self.original.isChecked() or not (show_en or self.mixed.isChecked()):
                feeds.append((self.tr("Original"), model.original, texts, provisional))
            if self.mixed.isChecked():
                feeds.append((self.tr("Immersion"), model.mixed, mixed_lines, partial))
            if show_en:
                feeds.append((self.tr(native.name), model.english, english_lines, ""))
            model.latest = latest
            model.publish(feeds)
        # Live translation arrives separately after the final caption. Do not
        # submit a second request for a phrase already being prepared.
        if not self.wants_translation:
            self._request_visible()
