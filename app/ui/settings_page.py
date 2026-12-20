"""Settings page."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QT_TRANSLATE_NOOP, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import QDialog, QStackedWidget, QFileDialog, QFontDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget
from qfluentwidgets import (
    ComboBox,
    ComboBoxSettingCard,
    CustomColorSettingCard,
    Slider, CheckBox, CaptionLabel, TogglePushButton, PrimaryPushButton, isDarkTheme, qconfig,
    FluentIcon,
    HyperlinkLabel,
    OptionsSettingCard,
    PushButton,
    PrimaryPushSettingCard,
    PushSettingCard,
    RangeSettingCard,
    ScrollArea,
    SettingCard,
    SettingCardGroup,
    SwitchSettingCard,
    TitleLabel,
    setCustomStyleSheet,
    setTheme,
)

from .. import APP_NAME, LICENSES_URL, REPO_URL, __version__
from ..immersion.languages import MODULES
from ..config import cfg, is_win11, native
from ..i18n import AUTO_LANGUAGE, available_languages
from ..models.catalog import is_default_catalog
from ..models.storage import models_dir
from ..paths import log_dir, to_setting
from .icons import app_icon
from .model_settings import DefaultModelCard, HardwareCard


# Strings of the widget library's color cards, translated by the app too: the library's own Traditional
# Chinese uses Mainland wording for them (默認顏色). The app's translation is checked first (app/i18n.py).
LIBRARY_STRINGS = (
    QT_TRANSLATE_NOOP("CustomColorSettingCard", "Default color"),
    QT_TRANSLATE_NOOP("CustomColorSettingCard", "Custom color"),
    QT_TRANSLATE_NOOP("CustomColorSettingCard", "Choose color"),
)


class AppInfoCard(PrimaryPushSettingCard):
    """App name, then the version with "View source" and "Licenses" links, plus the update button."""

    def __init__(self, parent=None):
        super().__init__(self.tr("Check for updates"), app_icon(), APP_NAME,
                         self.tr("Version {version}").format(version=__version__) + "  ·", parent)
        self.sourceLink = HyperlinkLabel(QUrl(REPO_URL), self.tr("Source code"), self)
        self.licenseLink = HyperlinkLabel(QUrl(LICENSES_URL), self.tr("Licenses"), self)
        self.separator = QLabel("·", self)
        self.separator.setObjectName("contentLabel")  # styled like the version text
        # Match the version text; the card's button rule would make the links 14 px.
        link_size = "HyperlinkLabel { font-size: 11px; }"
        for link in (self.sourceLink, self.licenseLink):
            setCustomStyleSheet(link, link_size, link_size)
        # Put the links on the version line, after the card's content text.
        row = QHBoxLayout()
        row.setSpacing(6)
        self.vBoxLayout.removeWidget(self.contentLabel)
        for w in (self.contentLabel, self.sourceLink, self.separator, self.licenseLink):
            row.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        self.vBoxLayout.addLayout(row)


class FontSettingCard(SettingCard):
    """Picks the caption font family with QFontDialog."""

    def __init__(self, parent=None):
        super().__init__(FluentIcon.FONT, self.tr("Caption font"), cfg.get(cfg.captionFont), parent)
        self.button = PushButton(self.tr("Choose font"), self)
        self.hBoxLayout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignRight)
        self.hBoxLayout.addSpacing(16)
        self.button.clicked.connect(self._choose)

    def _choose(self) -> None:
        current = QFont(cfg.get(cfg.captionFont), cfg.get(cfg.captionFontSize))
        ok, font = QFontDialog.getFont(current, self.window(), self.tr("Caption font"))
        # PySide6 returns (ok, font) or (font, ok) depending on the overload.
        if isinstance(ok, QFont):
            ok, font = font, ok
        if ok:
            cfg.set(cfg.captionFont, font.family())
            self.setContent(font.family())


class LanguageCard(SettingCard):
    """The UI language: Windows' choice, or one of the languages the app has a translation for."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(FluentIcon.LANGUAGE, self.tr("Interface language"),
                         self.tr("The language of the app. It changes when the app restarts."), parent)
        self.combo = ComboBox(self)
        self.combo.setMinimumWidth(220)
        self.combo.addItem(self.tr("Use system setting"), userData=AUTO_LANGUAGE)
        for code, name in available_languages():
            self.combo.addItem(name, userData=code)
        index = self.combo.findData(cfg.get(cfg.uiLanguage))
        self.combo.setCurrentIndex(max(index, 0))  # (a translation that's gone: the system setting)
        self.hBoxLayout.addWidget(self.combo, 0, Qt.AlignmentFlag.AlignRight)
        self.hBoxLayout.addSpacing(16)
        self.combo.currentIndexChanged.connect(self._on_index)

    def _on_index(self, index: int) -> None:
        if index >= 0:
            cfg.set(cfg.uiLanguage, self.combo.itemData(index))
            self.changed.emit()


class SettingsPage(QDialog):
    deviceChanged = Signal(str)
    modelFolderChanged = Signal(str)
    resetCatalogRequested = Signal()
    setupRequested = Signal()
    languageChanged = Signal()  # Settings → Language changed (it applies after a restart)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsPage")
        self.setWindowTitle(self.tr("Settings"))
        self.resize(1000, 680)
        self.setMinimumSize(640, 400)
        self.study = study = parent.immersion
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 16)
        root.addWidget(TitleLabel(self.tr("Settings"), self))
        row = QHBoxLayout()
        root.addLayout(row, 1)
        nav = ScrollArea(self)
        nav.setWidgetResizable(True)
        nav.setFixedWidth(218)
        nav.setStyleSheet("QScrollArea{background:transparent;border:none}")
        menu = QWidget()
        menu.setObjectName("settingsBody")
        nav.setWidget(menu)
        rail = QVBoxLayout(menu)
        rail.setSpacing(4)
        row.addWidget(nav)
        self.stack = QStackedWidget(self)
        row.addWidget(self.stack, 1)
        self.tabs = {}
        self.sections = {}
        self.pack_tabs = {}
        categories = ["General", "Languages", "Pack downloads", "Appearance", "Workspace", "Shortcuts", "Transcription", "Audio", "Summary"]
        groups = {"General": "APPLICATION", "Transcription": "PROCESSING", "Advanced": "SYSTEM"}
        titles = {"Transcription": "Speech & Translation"}
        for code, module in MODULES.items():
            fields = self.pack_tabs[code] = {}
            for key, feature in (("Vocabulary", "vocabulary_choices"), ("Dictionary", "reading_defaults"),
                                 ("Captions", "caption_readings"), ("Pronunciation", "pronunciation"),
                                 ("Exclusions", "word_key")):
                if getattr(module, feature, None):
                    name = key if key not in categories else f"{key}.{code}"
                    if not fields:
                        groups[name] = module.name.upper()
                    fields[key] = name
                    titles[name] = module.caption_readings["title"] if key == "Captions" else key
                    categories.append(name)
        categories.extend(("Advanced", "Browser integration", "About"))
        for name in categories:
            if name in groups:
                rail.addSpacing(6)
                rail.addWidget(CaptionLabel(groups[name], self))
            button = TogglePushButton(titles.get(name, name).replace("&", "&&"), self)
            button.setCheckable(True)
            button.setMinimumWidth(140)
            button.clicked.connect(lambda _, n=name: self.select(n))
            rail.addWidget(button)
            scroll = ScrollArea(self)
            scroll.setWidgetResizable(True)
            scroll.setStyleSheet("QScrollArea{background:transparent;border:none}")
            pane = QWidget()
            pane.setObjectName("settingsBody")
            scroll.setWidget(pane)
            self.tabs[name] = button, self.stack.addWidget(scroll)
            section = QVBoxLayout(pane)
            section.setAlignment(Qt.AlignTop)
            section.setSpacing(12)
            self.sections[name] = section
        from .browser_settings import populate
        self.refresh_browser = populate(self.sections["Browser integration"])
        rail.addStretch()
        done = PrimaryPushButton(self.tr("Done"), self)
        done.clicked.connect(self.accept)
        root.addWidget(done, 0, Qt.AlignRight)
        container = self
        self.shared = {}
        for name, title in (("Transcription", "Speech & Translation"), ("Audio", "Immersion audio"),
                            ("Workspace", "Floating captions"), ("Languages", "Spoken language")):
            section = self.sections[name]
            section.addWidget(TitleLabel(title, self))
            self.shared[name] = QVBoxLayout()
            section.addLayout(self.shared[name])

        def note(name, text):
            label = CaptionLabel(text, self)
            label.setWordWrap(True)
            self.sections[name].addWidget(label)

        from .language_manager import ReleasePanel, Downloads
        from ..immersion.pack_store import CATALOG
        from .exclusions import VocabularyManager
        note("Languages", "This selects the language you hear. Speech recognition works without a study pack. "
             "Change the app interface in General.")
        note("Languages", f"Native language · {native.name} (built in)")
        self.support = CaptionLabel(self)
        self.sections["Languages"].addWidget(self.support)
        header = QHBoxLayout()
        header.addWidget(TitleLabel("Language packs", self))
        header.addStretch()
        self.browse_packs = PrimaryPushButton("Pack downloads", self)
        self.browse_packs.clicked.connect(lambda: self.select("Pack downloads"))
        header.addWidget(self.browse_packs)
        self.sections["Languages"].addLayout(header)
        note("Languages", "Restart after changing a language pack. Voices and recordings update immediately. "
             "Disabling a pack keeps your preferences.")
        self.sections["Pack downloads"].addWidget(TitleLabel("Pack downloads", self))
        summary_link = PushButton("Discussion summary · Manage local engine", self)
        summary_link.clicked.connect(lambda: self.select("Summary"))
        self.sections["Pack downloads"].addWidget(summary_link)
        self.downloads = Downloads(CATALOG, self)
        study.voiceRequested.connect(self.offer_voice)
        self.sections["Pack downloads"].addWidget(self.downloads)
        self.release_panels = []
        for item in CATALOG:
            def jump(_, code=item.code):
                tabs = self.pack_tabs.get(code)
                if tabs:
                    self.select(next(iter(tabs.values())))
            panel = ReleasePanel(item, jump, self)
            self.release_panels.append(panel)
            self.sections["Languages"].addWidget(panel)
            self.downloads.changed.connect(panel.refresh)
        self.empty_packs = CaptionLabel("No language packs installed. Select Pack downloads to get started.", self)
        self.empty_packs.setWordWrap(True)
        self.sections["Languages"].addWidget(self.empty_packs)
        if not any(item.component for item in CATALOG):
            note("Languages", "No optional components are available for this release.")
        note("Transcription", f"Translation output is {native.name}. Enable the {native.name} panel in Layout → Edit layout and modules. "
             "Model changes apply on the next start of transcription.")
        self.reading_checks = {}
        for code, module in MODULES.items():
            fields = self.pack_tabs[code]
            if "Pronunciation" in fields:
                from .pronunciation import add_controls
                add_controls(self.sections[fields["Pronunciation"]], module, self)
            if "Exclusions" in fields:
                manager = VocabularyManager(study, self)
                manager.language.setCurrentText(module.name)
                manager.language.hide()
                self.sections[fields["Exclusions"]].addWidget(manager)
                if fields["Exclusions"] == "Exclusions":
                    self.manager = manager
            defaults = getattr(module, "reading_defaults", {})
            if not defaults:
                continue
            tab = fields["Dictionary"]
            section = self.sections[tab]
            section.addWidget(TitleLabel(f"{module.name} readings", self))
            if tab == "Dictionary":
                self.hover_preview = CheckBox("Show translations on hover for all languages", self)
                self.hover_preview.setChecked(cfg.get(cfg.hoverPreview))
                cfg.hoverPreview.valueChanged.connect(self.hover_preview.setChecked)
                self.hover_preview.clicked.connect(lambda on: cfg.set(cfg.hoverPreview, on))
                section.addWidget(self.hover_preview)
                note(tab, "Words still enlarge on hover. Click a word to open the dictionary at any time.")
            note(tab, "Choose which readings appear in hover previews and the dictionary panel.")
            for label, default in defaults.items():
                key = f"{code}.{label}"
                check = CheckBox(label, self)
                check.setChecked(bool(cfg.get(cfg.readings).get(key, default)))
                check.toggled.connect(lambda on, k=key: self.set_reading(k, on))
                section.addWidget(check)
                self.reading_checks[key] = check
        self.annotation_controls = {}
        for module in MODULES.values():
            if getattr(module, "caption_readings", None):
                self.add_annotation_controls(module)

        self.densities = {}
        self.vocabulary_controls = {}
        for code, module in MODULES.items():
            choices = getattr(module, "vocabulary_choices", ())
            if not choices:
                continue
            tab = self.pack_tabs[code]["Vocabulary"]
            section = self.sections[tab]
            section.addSpacing(8)
            section.addWidget(TitleLabel(f"{module.name} vocabulary", self))
            selector = ComboBox(self)
            selector.addItems(list(choices))
            choice = cfg.get(cfg.vocabulary).get(code)
            selector.setCurrentText(choice if choice in choices else choices[0])
            selector.currentTextChanged.connect(lambda v, k=code: study.set_vocabulary(k, v))
            section.addWidget(selector)
            note(tab, module.vocabulary_help)
            label = CaptionLabel(self)
            slider = Slider(Qt.Horizontal, self)
            slider.setRange(0, 100)
            self.densities[code] = slider, label
            section.addWidget(label)
            section.addWidget(slider)
            slider.valueChanged.connect(study.slider.setValue)
            note(tab, "Density follows the current spoken language. Select this language or automatic detection to adjust it.")
            self.vocabulary_controls[code] = selector
        study.slider.valueChanged.connect(self.sync_language)
        study.live.languageChanged.connect(self.sync_language)
        self.sync_language()
        from .shortcuts import ShortcutSettings
        from .summary_settings import SummarySettings
        self.summary_panel = SummarySettings(parent.summary_service, self)
        self.sections["Summary"].addWidget(self.summary_panel)
        self.shortcut_settings = ShortcutSettings(self.sections["Shortcuts"], self)
        cable = PushSettingCard("Check or install", FluentIcon.VOLUME, "VB-CABLE · VB-Audio",
                                "Optional driver for synchronized system audio", self)
        cable.clicked.connect(self.setup_cable)
        self.sections["Audio"].addWidget(cable)
        self.sections["Audio"].addWidget(SwitchSettingCard(FluentIcon.HISTORY, "Resume last file",
            "Reopen the last local file paused at the saved position", cfg.resumeMedia, self))
        cfg.resumeMedia.valueChanged.connect(lambda enabled: None if enabled else cfg.set(cfg.lastMedia, {}))
        self.subtitle_files = {}
        for attr, setting, label in (("external", cfg.captionSource, "Original captions"),
                                     ("external_translation", cfg.translationSource, f"{native.name} translation")):
            self.sections["Audio"].addWidget(ComboBoxSettingCard(
                setting, FluentIcon.VIDEO, label, "Applies when you start file playback",
                texts=["Automatic", "Whisper", "Embedded subtitles", "External SRT / VTT"], parent=self))
            card = PushSettingCard("Choose…", FluentIcon.FOLDER, label + " file",
                                   "Choose subtitles for the current video or audio", self)
            card.clicked.connect(lambda checked=False, key=attr: self.choose_subtitles(key))
            self.sections["Audio"].addWidget(card)
            self.subtitle_files[attr] = card
        note("Audio", "Automatic looks for matching subtitle files and embedded text before using Whisper. "
             "Use names like film.ja.srt and film.en.vtt. Word highlights are estimated for subtitles.")
        self.sections["Audio"].addWidget(study.buffer)
        study.buffer.show()
        self.sections["Audio"].addWidget(study.routing)
        self.sections["Audio"].addWidget(study.auto_route)
        study.routing.setVisible(study.buffer.isChecked())
        study.auto_route.setVisible(study.buffer.isChecked())
        note("Audio", "Buffered audio applies to sessions started in Immersion. Stop the session before changing "
             "routing. Synchronized playback uses a calibrated delay and completed captions.")
        self.sections["Audio"].addWidget(QLabel("Replay history", self))
        history = ComboBox(self)
        for seconds in (30, 60, 120):
            history.addItem(f"{seconds} seconds", userData=seconds)
        history.setCurrentIndex((30, 60, 120).index(cfg.get(cfg.replaySeconds)))
        history.currentIndexChanged.connect(lambda _: cfg.set(cfg.replaySeconds, history.currentData()))
        self.sections["Audio"].addWidget(history)
        note("Audio", "Buffered sessions keep audio in memory until Stop. Pause keeps capturing. "
             "Older audio expires when history fills. Changes apply on next Start.")
        note("Workspace", "Use Layout → Edit layout and modules in Immersion to position panels and change their text.")
        self._restore = []
        self.finished.connect(self.restore_controls)
        qconfig.themeChanged.connect(self.theme)
        self.theme()

        # Appearance
        g = SettingCardGroup(self.tr("Appearance"), container)
        self.theme_card = OptionsSettingCard(
            cfg.themeMode, FluentIcon.BRUSH, self.tr("Theme"), self.tr("Light, dark, or follow Windows"),
            texts=[self.tr("Light"), self.tr("Dark"), self.tr("Use system setting")], parent=g)
        self.theme_card.optionChanged.connect(lambda item: setTheme(cfg.get(item), lazy=True))
        g.addSettingCard(self.theme_card)
        self.mica_card = SwitchSettingCard(FluentIcon.TRANSPARENT, self.tr("Mica effect"),
                                           self.tr("Translucent window background (Windows 11)"), cfg.micaEnabled, g)
        self.mica_card.setVisible(is_win11())
        g.addSettingCard(self.mica_card)
        self.sections["Appearance"].addWidget(g)
        g = SettingCardGroup(self.tr("General"), container)
        g.addSettingCard(SwitchSettingCard(FluentIcon.PIN, self.tr("Remember workspace"),
                                           self.tr("Restore window size, position and the last caption view on launch"),
                                           cfg.rememberWindow, g))
        g.addSettingCard(SwitchSettingCard(FluentIcon.MINIMIZE, self.tr("Minimize to tray"),
                                           self.tr("Off keeps the app on the taskbar. When on, use the tray icon to restore or quit."),
                                           cfg.minimizeToTray, g))
        self.language_card = LanguageCard(g)
        self.language_card.changed.connect(self.languageChanged)
        g.addSettingCard(self.language_card)
        self.sections["General"].addWidget(g)

        # Captions
        g = SettingCardGroup(self.tr("Captions"), container)
        g.addSettingCard(FontSettingCard(g))
        g.addSettingCard(RangeSettingCard(cfg.captionFontSize, FluentIcon.FONT_SIZE, self.tr("Caption size"),
                                          self.tr("Font size on the Live captions page"), g))
        g.addSettingCard(CustomColorSettingCard(cfg.finalColor, FluentIcon.PALETTE, self.tr("Caption color"),
                                                self.tr("Finished lines"), g))
        g.addSettingCard(CustomColorSettingCard(cfg.partialColor, FluentIcon.PALETTE, self.tr("Partial caption color"),
                                                self.tr("The line that is still being recognized"), g))
        self.sections["Appearance"].addWidget(g)

        # Overlay
        g = SettingCardGroup(self.tr("Floating overlay"), container)
        g.addSettingCard(RangeSettingCard(cfg.overlayFontSize, FluentIcon.FONT_SIZE, self.tr("Overlay text size"),
                                          self.tr("Font size in the floating overlay"), g))
        g.addSettingCard(RangeSettingCard(cfg.overlayOpacity, FluentIcon.TRANSPARENT, self.tr("Background opacity"),
                                          self.tr("0% is fully see-through, 100% is solid"), g))
        g.addSettingCard(CustomColorSettingCard(cfg.overlayTextColor, FluentIcon.PALETTE, self.tr("Overlay text color"),
                                                self.tr("The line still being recognized is shown in a softer shade"),
                                                g))
        g.addSettingCard(CustomColorSettingCard(cfg.overlayBackground, FluentIcon.PALETTE,
                                                self.tr("Overlay background color"),
                                                self.tr("Its transparency is set by Background opacity"), g))
        g.addSettingCard(SwitchSettingCard(FluentIcon.PIN, self.tr("Click-through"),
                                           self.tr("Mouse clicks pass through the overlay to the window below"),
                                           cfg.overlayClickThrough, g))
        self.sections["Workspace"].addWidget(g)
        g = SettingCardGroup(self.tr("Immersion playback"), container)
        g.addSettingCard(SwitchSettingCard(FluentIcon.FONT_SIZE, self.tr("Highlight spoken words"),
                                          self.tr("Follows new Original and Immersion captions in files and synchronized audio"),
                                          cfg.spokenHighlight, g))
        self.sections["Workspace"].addWidget(g)

        # Speech recognition
        g = SettingCardGroup(self.tr("Speech recognition"), container)
        self.live_model_card = DefaultModelCard(parent, True, g)
        g.addSettingCard(self.live_model_card)
        self.default_model_card = DefaultModelCard(parent, False, g)
        g.addSettingCard(self.default_model_card)
        self.hardware_card = HardwareCard(parent, g)
        g.addSettingCard(self.hardware_card)
        self.device_card = ComboBoxSettingCard(
            cfg.device, FluentIcon.SPEED_HIGH, self.tr("Device"),
            self.tr("Automatic uses a compatible GPU or falls back to CPU"),
            texts=[self.tr("Automatic"), self.tr("NVIDIA GPU"), self.tr("CPU")], parent=g)
        cfg.device.valueChanged.connect(lambda v: self.deviceChanged.emit(str(v)))
        g.addSettingCard(self.device_card)
        # (Same order as CHINESE_OUTPUTS: off, traditional, simplified.)
        self.chinese_card = ComboBoxSettingCard(
            cfg.chineseOutput, FluentIcon.LANGUAGE, self.tr("Chinese output"),
            self.tr("Write Chinese captions in Traditional or Simplified characters, with OpenCC"),
            texts=[self.tr("As recognized"), self.tr("Traditional Chinese"), self.tr("Simplified Chinese")],
            parent=g)
        g.addSettingCard(self.chinese_card)
        self.folder_card = PushSettingCard(self.tr("Choose folder"), FluentIcon.FOLDER, self.tr("Model folder"),
                                           str(models_dir()), g)
        self.folder_card.clicked.connect(self._choose_folder)
        g.addSettingCard(self.folder_card)
        self.reset_card = PushSettingCard(self.tr("Reset"), FluentIcon.SYNC, self.tr("Reset model list"),
                                          self.tr("Bring back the preset models and remove the ones you added"), g)
        self.reset_card.clicked.connect(self.resetCatalogRequested)
        g.addSettingCard(self.reset_card)
        self.refresh_models()
        self.sections["Transcription"].addWidget(g)

        # Advanced
        g = SettingCardGroup(self.tr("Advanced"), container)
        setup = PushSettingCard(self.tr("Open"), FluentIcon.ROBOT, self.tr("Model calibration"),
                                self.tr("Choose GPU support, a model and the model loaded at start-up again"), g)
        setup.clicked.connect(self.setupRequested)
        g.addSettingCard(setup)
        logs =PushSettingCard(self.tr("Open folder"), FluentIcon.DOCUMENT, self.tr("Logs"), str(log_dir()), g)
        logs.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_dir()))))
        g.addSettingCard(logs)
        self.sections["Advanced"].addWidget(g)

        # About
        g = SettingCardGroup(self.tr("About"), container)
        self.about_card = AppInfoCard(g)
        g.addSettingCard(self.about_card)
        g.addSettingCard(SwitchSettingCard(FluentIcon.UPDATE, "Check for updates at startup",
                                           "Contact GitHub once a day. Downloads only start when you choose.",
                                           cfg.updateChecks, g))
        self.sections["About"].addWidget(g)

        self.select("General")

    def theme(self, *_):
        color = "#242424" if isDarkTheme() else "#f5f6fa"
        self.setStyleSheet("QDialog#settingsPage, QWidget#settingsBody {background:" + color + ";}")

    def sync_language(self, *_):
        profile = self.study.profile
        module = MODULES.get(profile)
        if profile == "auto":
            text = "Automatic detection uses matching active packs."
        elif module:
            text = f"{module.name} study features are active."
        else:
            text = "No active study pack for this language. Speech recognition is still available."
        self.support.setText(text)
        for code, (slider, label) in self.densities.items():
            active = profile in ("auto", code)
            value = self.study.slider.value() if active else cfg.get(cfg.languageProfiles).get(code, {}).get("density", cfg.get(cfg.density))
            slider.blockSignals(True)
            slider.setValue(value)
            slider.blockSignals(False)
            slider.setEnabled(active)
            label.setText(f"Inline hint density   {value}%")

    def add_annotation_controls(self, module):
        from .annotations import options
        schema = module.caption_readings
        section = self.sections[self.pack_tabs[module.code]["Captions"]]
        section.addWidget(TitleLabel(schema["title"], self))
        values = options(module)
        controls = self.annotation_controls[module.code] = {}

        def change(field, value):
            key = f"{module.code}.{field}"
            cfg.set(cfg.annotations, {**cfg.get(cfg.annotations), key: value})

        for field, spec in schema.items():
            if field == "title":
                continue
            label, default, *args = spec
            value = values[field]
            if isinstance(default, bool):
                control = CheckBox(label, self)
                control.setChecked(value)
                control.clicked.connect(lambda on, k=field: change(k, on))
                cfg.annotations.valueChanged.connect(
                    lambda _, c=control, k=field: c.setChecked(options(module)[k]))
                section.addWidget(control)
            else:
                row = QHBoxLayout()
                row.addWidget(CaptionLabel(label, self))
                row.addStretch()
                if isinstance(default, int):
                    control = Slider(Qt.Horizontal, self)
                    control.setRange(*args)
                    control.setFixedWidth(210)
                    control.setValue(value)
                    number = CaptionLabel(f"{value}%", self)
                    number.setFixedWidth(45)
                    control.valueChanged.connect(lambda v, n=number: n.setText(f"{v}%"))
                    control.valueChanged.connect(lambda v, k=field: change(k, v))
                    row.addWidget(control)
                    row.addWidget(number)
                else:
                    control = ComboBox(self)
                    control.setFixedWidth(210)
                    control.addItems(list(args[0]))
                    control.setCurrentText(value)
                    control.currentTextChanged.connect(lambda v, k=field: change(k, v))
                    row.addWidget(control)
                section.addLayout(row)
            controls[field] = control

    def set_reading(self, key, enabled):
        cfg.set(cfg.readings, {**cfg.get(cfg.readings), key: enabled})
        self.study.workspace.draw()

    def select(self, name):
        if name == "Browser integration":
            self.refresh_browser()
        if name == "Audio":
            for attr, card in self.subtitle_files.items():
                card.setContent(getattr(self.study.media, attr, "") or
                                "Choose subtitles for the current video or audio")
        if name == "Pack downloads":
            self.downloads.refresh()
        elif name == "Languages":
            for panel in self.release_panels:
                panel.refresh()
            self.empty_packs.setVisible(not any(not p.item.component and not p.isHidden() for p in self.release_panels))
        for key, (button, index) in self.tabs.items():
            button.setChecked(key == name)
        self.stack.setCurrentIndex(self.tabs[name][1])

    def choose_subtitles(self, attr):
        from ..core.subtitles import read
        from PySide6.QtWidgets import QMessageBox
        if not self.study.file_selected or self.parent().controller.is_running:
            QMessageBox.information(self, "File captions", "Open a media file and stop playback first.")
            return
        media = self.study.media
        original = attr == "external"
        file, _ = QFileDialog.getOpenFileName(self, "Original captions" if original else native.name + " translation", str(media.path.parent),
                                               "Text subtitles (*.srt *.vtt)")
        if file:
            if not read(file):
                QMessageBox.warning(self, "File captions", "No readable cues. Use UTF-8 or UTF-16 SRT or VTT up to 4 MB.")
                return
            other = media.external_translation if original else media.external
            if other and Path(other) == Path(file):
                QMessageBox.warning(self, "File captions", "Choose a different file for each language.")
                return
            setattr(media, attr, file)
            cfg.set(cfg.captionSource if original else cfg.translationSource, "external")
            self.subtitle_files[attr].setContent(file)

    def setup_cable(self):
        if self.parent().controller.is_running:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(self, "VB-CABLE", "Stop playback or capture before checking the audio driver.")
            return
        from .cable_setup import open_setup
        open_setup(self)
        if self.study.buffer.isChecked():
            self.study._buffer_changed(True, persist=False)

    def offer_voice(self, code, component):
        self.present("Pack downloads")
        self.downloads.offer(code, component)

    def present(self, name="General"):
        self.study.workspace.popup.dismiss()
        self.refresh_models()
        self.hardware_card.refresh()
        self.select(name)
        if not self._restore:
            live = self.study.live
            bars = live.controls.layout()
            # Keep the actual selectors and their download, device and language signals.
            for widget, row, tab in ((live.lang_combo, 1, "Languages"),
                                     (live.overlay_btn, 0, "Workspace"),
                                     (live.source_btn, 0, "Audio")):
                layout = bars.itemAt(row).layout()
                self._restore.append((layout, layout.indexOf(widget), widget))
                self.shared[tab].addWidget(widget)
                widget.setVisible(widget is not live.source_btn or not (self.parent()._buffering or self.study.active and self.study.buffer.isChecked()))
        self.show()
        self.raise_()
        self.activateWindow()

    def restore_controls(self, *_):
        for card in (self.live_model_card, self.default_model_card):
            if not card.pending:
                card.candidate = None
        while self._restore:
            layout, index, widget = self._restore.pop()
            layout.insertWidget(index, widget)
            widget.show()
        study = self.study
        study.live.source_btn.setVisible(not (self.parent()._buffering or study.active and study.buffer.isChecked()))


    def refresh_models(self) -> None:
        """The model list changed: update the default-model choice and the Reset button."""
        self.live_model_card.refresh_models()
        self.default_model_card.refresh_models()
        self.reset_card.button.setEnabled(not is_default_catalog())

    def _choose_folder(self) -> None:
        current = str(models_dir())
        folder = QFileDialog.getExistingDirectory(self, self.tr("Choose the model folder"), current)
        if folder and os.path.normcase(os.path.abspath(folder)) != os.path.normcase(current):
            cfg.set(cfg.modelFolder, to_setting(folder))  # relative inside the app folder, so it can move
            self.folder_card.setContent(str(models_dir()))
            self.modelFolderChanged.emit(folder)
