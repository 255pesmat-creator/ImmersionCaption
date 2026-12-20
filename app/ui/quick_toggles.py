"""Compact, two-way shortcuts to existing immersion settings."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QToolButton, QVBoxLayout, QWidget
from qfluentwidgets import FluentIcon, isDarkTheme, themeColor

from ..config import cfg
from ..immersion.languages import MODULES
from .annotations import options


class FeatureButton(QToolButton):
    def __init__(self, parent, icon, name, explanation):
        super().__init__(parent)
        self.symbol = icon
        self.setFixedSize(40, 40)
        self.setCheckable(True)
        self.setAccessibleName(name)
        self.setAccessibleDescription(explanation)
        self.setToolTip(f"{name} — {explanation}")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(.42)
        accent = QColor(themeColor())
        on = self.isChecked()
        ink = QColor("#c3c8d4" if isDarkTheme() else "#616775")
        wash = QColor(accent if on else ink)
        wash.setAlpha(52 if self.isDown() else 34 if self.underMouse() else 20 if on else 0)
        painter.setPen(QPen(accent, 1.5) if self.hasFocus() else Qt.NoPen)
        painter.setBrush(wash)
        painter.drawRoundedRect(QRectF(1, 1, 38, 38), 7, 7)
        painter.save()
        if isinstance(self.symbol, str):
            font = self.font()
            font.setPixelSize(19)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor("#ffffff" if isDarkTheme() else "#141921"))
            painter.drawText(QRectF(5, 4, 23, 23), Qt.AlignCenter, self.symbol)
        else:
            self.symbol.render(painter, QRectF(7, 7, 18, 18))
        painter.restore()
        painter.setPen(QPen(accent if on else ink, 1.2))
        painter.setBrush(accent if on else Qt.NoBrush)
        painter.drawRoundedRect(QRectF(23, 23, 11, 11), 2.5, 2.5)
        if on:
            painter.setPen(QPen(QColor("white" if accent.lightness() < 152 else "#18212b"),
                                1.6, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(25, 28, 28, 31)
            painter.drawLine(28, 31, 32, 26)


class QuickToggles(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.setAccessibleName("Immersion quick settings")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 3, 0, 0)
        layout.setSpacing(4)
        self.readings = {}
        self.variants = {}
        for code, module in MODULES.items():
            schema = getattr(module, "caption_readings", None)
            if not schema or "enabled" not in schema:
                continue
            button = FeatureButton(self, getattr(module, "reading_glyph", FluentIcon.LANGUAGE), schema["title"],
                                   getattr(module, "reading_tip", f"Show {module.name} readings above words in captions."))
            button.clicked.connect(lambda on, k=code: cfg.set(
                cfg.annotations, {**cfg.get(cfg.annotations), f"{k}.enabled": on}))
            self.readings[code] = button
            layout.addWidget(button)
            variant = getattr(module, "caption_variant", None)
            if variant:
                toggle = FeatureButton(self, variant.glyph, variant.title, variant.tip)
                toggle.clicked.connect(lambda on, k=code: cfg.set(
                    cfg.annotations, {**cfg.get(cfg.annotations), f"{k}.variant": on}))
                self.variants[code] = toggle
                layout.addWidget(toggle)
        cfg.annotations.valueChanged.connect(self.sync_readings)
        self.sync_readings()
        self.dictionary = FeatureButton(self, FluentIcon.DICTIONARY, "Popup dictionary",
                                        "Show a definition when you hover over a word. You can still click words when off.")
        self.highlight = FeatureButton(self, FluentIcon.PENCIL_INK, "Highlight spoken words",
                                       "Follow each spoken word in new captions during file or synchronized audio playback.")
        for button, item in ((self.dictionary, cfg.hoverPreview), (self.highlight, cfg.spokenHighlight)):
            button.setChecked(cfg.get(item))
            button.clicked.connect(lambda on, setting=item: cfg.set(setting, on))
            item.valueChanged.connect(button.setChecked)
            layout.addWidget(button)
        # The enabled wrapper still receives Qt tooltip events when the control
        # itself is disabled. Keep the same hit target as the other rail icons.
        self.summary_host = QWidget(self)
        self.summary_host.setFixedSize(40, 40)
        self.summary = FeatureButton(self.summary_host, FluentIcon.CHAT, "Discussion summary", "")
        self.summary_state(False)
        layout.addWidget(self.summary_host)
        layout.addStretch()
        self.set_profile(getattr(page, "profile", "auto"))

    def summary_state(self, installed):
        on = installed and cfg.get(cfg.summaryEnabled)
        tip = ("Turn off summaries and unload the local model." if on else
               "Enable local summaries. The model loads when you request a recap.") if installed else (
               "The local engine is not installed. Go to Settings → Summary → Download engine.")
        self.summary.setEnabled(installed)
        self.summary.setChecked(on)
        self.summary.setAttribute(Qt.WA_TransparentForMouseEvents, not installed)
        self.summary.setToolTip("Discussion summary — " + tip)
        self.summary.setAccessibleDescription(tip)
        self.summary_host.setToolTip(self.summary.toolTip())

    def sync_readings(self, *_):
        for code, button in self.variants.items():
            button.setChecked(options(MODULES[code])["variant"])
        for code, button in self.readings.items():
            button.setChecked(options(MODULES[code])["enabled"])

    def set_profile(self, profile):
        for code, button in self.variants.items():
            button.setVisible(profile in ("auto", code))
        for code, button in self.readings.items():
            button.setVisible(profile in ("auto", code))
        self.dictionary.setVisible(any(hasattr(module, "lookup") and profile in ("auto", code)
                                       for code, module in MODULES.items()))
