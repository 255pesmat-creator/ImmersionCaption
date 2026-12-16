"""Explicit per-pack assistance choices. Never record encounters or lookups."""
from time import monotonic

from PySide6.QtCore import Qt, QSignalBlocker, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QVBoxLayout, QWidget)
from qfluentwidgets import (CheckBox, ComboBox, LineEdit, PushButton, CaptionLabel,
                            TitleLabel, isDarkTheme)

from ..config import cfg
from .pronunciation import ListenButton
from ..immersion.languages import MODULES


class ExclusionChecks(QWidget):
    def __init__(self, page, parent):
        super().__init__(parent)
        self.page = page
        self.code = self.key = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 7)
        layout.setSpacing(2)
        self.translation = CheckBox("Hide inline translation", self)
        self.reading = CheckBox(self)
        for check in (self.translation, self.reading):
            layout.addWidget(check)
            check.toggled.connect(self.change)
        self.hide()

    def bind(self, code, key):
        self.code, self.key = code, key
        self.sync()

    def sync(self):
        module = MODULES.get(self.code)
        if not self.key or not hasattr(module, "word_key"):
            self.hide()
            return
        schema = getattr(module, "caption_readings", {})
        self.reading.setVisible(hasattr(module, "annotated_words"))
        self.reading.setText("Hide " + schema.get("title", "readings").lower())
        self.setToolTip("Applies to the dictionary form " + self.key)
        mask = cfg.get(cfg.exclusions).get(self.code, {}).get(self.key, 0)
        for check, flag in ((self.translation, 1), (self.reading, 2)):
            with QSignalBlocker(check):
                check.setChecked(bool(mask & flag))
        self.show()

    def change(self):
        if self.key:
            mask = int(self.translation.isChecked()) + 2 * int(self.reading.isChecked())
            self.page.set_exclusion(self.code, self.key, mask)


class WordPopup(QFrame):
    """Non-modal preview. Keep clicks and mouse selection available in the caption."""
    def __init__(self, workspace):
        super().__init__(workspace, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setObjectName("wordPopup")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_StyledBackground)
        self.browser = None
        self.timer = QTimer(self)
        self.timer.setInterval(80)
        self.timer.timeout.connect(self.track)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 7)
        layout.setSpacing(4)
        self.info = QLabel(self)
        self.info.setTextFormat(Qt.RichText)
        self.info.setFixedWidth(244)
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.listen = ListenButton(workspace.page, self)
        layout.addWidget(self.listen)
        from .saved import SaveWord
        self.save_word = SaveWord(self)
        layout.addWidget(self.save_word)
        self.checks = ExclusionChecks(workspace.page, self)
        cfg.exclusions.valueChanged.connect(self.sync)
        layout.addWidget(self.checks)

    def sync(self, *_):
        if self.isVisible():
            self.checks.sync()

    def present(self, browser, entry, html, rect=None, source=None):
        self.dismiss()
        self.browser = browser
        self.listen.bind(entry)
        self.save_word.bind(entry, source)
        self.checks.bind(entry.language, entry.key)
        bg, fg, edge = ("#232534", "#f4f4ff", "#525478") if isDarkTheme() else ("#ffffff", "#252643", "#c9cee9")
        self.setStyleSheet(f"QFrame#wordPopup {{background:{bg};border:1px solid {edge};border-radius:9px}}"
                           f"QLabel {{color:{fg}}}")
        self.info.setText(html)
        self.adjustSize()
        area = QApplication.screenAt(QCursor.pos()) or browser.screen()
        bounds = area.availableGeometry()
        rect = rect or browser.word_rect(browser.viewport().mapFromGlobal(QCursor.pos()), entry.start, entry.end)
        self.anchor = rect.adjusted(-3, -3, 3, 3)
        x = min(max(bounds.left(), rect.center().x()-self.width()//2), bounds.right()-self.width()+1)
        y = rect.bottom()+4
        if y+self.height() > bounds.bottom():
            y = max(bounds.top(), rect.top()-self.height()-4)
        self.move(x, y)
        self.until = monotonic()+.4
        self.show()
        self.timer.start()

    def track(self):
        point = QCursor.pos()
        if not self.browser or not self.browser.isVisible() or self.browser.window().isMinimized():
            self.dismiss()
        elif self.frameGeometry().contains(point) or self.anchor.contains(point):
            self.until = monotonic()+.24
        elif monotonic() > self.until:
            self.dismiss()

    def dismiss(self):
        self.timer.stop()
        self.browser = None
        self.hide()


class VocabularyManager(QWidget):
    def __init__(self, page, parent):
        super().__init__(parent)
        self.page = page
        layout = QVBoxLayout(self)
        layout.addWidget(TitleLabel("Manual exclusions", self))
        note = CaptionLabel("Only words you choose appear here. Uncheck both options to remove a word.", self)
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QHBoxLayout()
        self.language = ComboBox(self)
        for code, module in MODULES.items():
            if hasattr(module, "word_key"):
                self.language.addItem(module.name, userData=code)
                if code == page.profile:
                    self.language.setCurrentIndex(self.language.count()-1)
        row.addWidget(self.language)
        self.search = LineEdit(self)
        self.search.setPlaceholderText("Search by dictionary form")
        row.addWidget(self.search, 1)
        layout.addLayout(row)
        self.list = QListWidget(self)
        self.list.setMinimumHeight(132)
        layout.addWidget(self.list)
        self.checks = ExclusionChecks(page, self)
        layout.addWidget(self.checks)
        buttons = QHBoxLayout()
        self.remove = PushButton("Remove selected", self)
        self.reset = PushButton("Reset language…", self)
        buttons.addWidget(self.remove)
        buttons.addStretch()
        buttons.addWidget(self.reset)
        layout.addLayout(buttons)
        self.remove.clicked.connect(self.remove_selected)
        self.reset.clicked.connect(self.reset_language)
        self.list.currentItemChanged.connect(self.choose)
        self.language.currentIndexChanged.connect(self.refresh)
        self.search.textChanged.connect(self.refresh)
        cfg.exclusions.valueChanged.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        code = self.language.currentData()
        words = cfg.get(cfg.exclusions).get(code, {})
        query = self.search.text().casefold().strip()
        selected = self.checks.key
        self.list.clear()
        self.reset.setEnabled(bool(words))
        title = getattr(MODULES.get(code), "caption_readings", {}).get("title", "Readings")
        for key in sorted(words):
            if query not in key.casefold():
                continue
            flags = words[key]
            labels = [text for bit, text in ((1, "Translation"), (2, title)) if flags & bit]
            item = QListWidgetItem(key + "     ·     " + " + ".join(labels))
            item.setData(Qt.UserRole, key)
            self.list.addItem(item)
            if key == selected:
                self.list.setCurrentItem(item)
        if not self.list.currentItem():
            self.choose(None)
        if not self.list.count():
            empty = QListWidgetItem("No matching words" if query else "No exclusions for this language")
            empty.setFlags(Qt.NoItemFlags)
            self.list.addItem(empty)

    def choose(self, item, *_):
        key = item.data(Qt.UserRole) if item else ""
        self.remove.setEnabled(bool(key))
        self.checks.bind(self.language.currentData(), key)

    def remove_selected(self):
        if self.checks.key:
            self.page.set_exclusion(self.checks.code, self.checks.key, 0)

    def reset_language(self):
        if QMessageBox.question(self, "Reset exclusions",
                                f"Remove all exclusions for {self.language.currentText()}, including hidden search results?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.page.set_exclusion(self.language.currentData(), None, 0)
