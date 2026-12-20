"""Explicit per-pack assistance choices. Never record encounters or lookups."""
from time import monotonic

from PySide6.QtCore import QEvent, QObject, QRect, Qt, QSignalBlocker, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QVBoxLayout, QWidget)
from qfluentwidgets import (CheckBox, ComboBox, LineEdit, PushButton, CaptionLabel,
                            TitleLabel, isDarkTheme)

from ..config import cfg
from .pronunciation import ListenButton
from ..immersion.languages import MODULES, lookup_word
from ..immersion.contracts import Definition
from .async_utils import run_async


class ExclusionChecks(QWidget):
    def __init__(self, page, parent):
        super().__init__(parent)
        self.page = page
        self.code = self.key = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 7)
        layout.setSpacing(2)
        self.translation = CheckBox("Hide inline translation", self)
        self.prefer = CheckBox("Translate more often", self)
        self.prefer.setToolTip("Prioritize this word when choosing inline translations at your current density.")
        self.reading = CheckBox(self)
        for check in (self.translation, self.prefer, self.reading):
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
        self.prefer.setVisible(getattr(module, "supports_priority", False))
        self.reading.setVisible(hasattr(module, "annotated_words"))
        self.reading.setText("Hide " + schema.get("title", "readings").lower())
        self.setToolTip("Applies to the dictionary form " + self.key)
        mask = cfg.get(cfg.exclusions).get(self.code, {}).get(self.key, 0)
        for check, flag in ((self.translation, 1), (self.reading, 2), (self.prefer, 4)):
            with QSignalBlocker(check):
                check.setChecked(bool(mask & flag))
        self.show()

    def change(self):
        if self.key:
            if self.sender() in (self.translation, self.prefer) and self.sender().isChecked():
                other = self.prefer if self.sender() is self.translation else self.translation
                with QSignalBlocker(other):
                    other.setChecked(False)
            mask = (int(self.translation.isChecked()) | 2 * int(self.reading.isChecked())
                    | 4 * int(self.prefer.isChecked()))
            self.page.set_exclusion(self.code, self.key, mask, 2 if self.sender() is self.reading else 5)


class WordPopup(QFrame):
    """Non-modal preview. Keep clicks and mouse selection available in the caption."""
    def __init__(self, workspace, parent=None):
        super().__init__(parent or workspace, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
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
        self.raise_()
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


class ListWordHover(QObject):
    """Preview just the word at the start of a row without selecting it."""
    def __init__(self, listing, popup, word_for, preview):
        super().__init__(listing)
        self.listing = listing
        self.popup = popup
        self.word_for = word_for
        self.preview = preview
        self.item = None
        self.timer = QTimer(self, singleShot=True, interval=300)
        self.timer.timeout.connect(self.open)
        listing.setMouseTracking(True)
        listing.viewport().installEventFilter(self)
        listing.verticalScrollBar().valueChanged.connect(self.cancel)
        listing.horizontalScrollBar().valueChanged.connect(self.cancel)
        cfg.hoverPreview.valueChanged.connect(self.cancel)

    def cancel(self, *_):
        self.timer.stop()
        self.item = None
        if self.popup.browser is self.listing:
            self.popup.dismiss()

    def target(self):
        listing = self.listing
        view = listing.viewport()
        pos = view.mapFromGlobal(QCursor.pos())
        if not view.isVisible() or not view.rect().contains(pos):
            return None
        item = listing.itemAt(pos)
        word = self.word_for(item) if item is not None else None
        if not word:
            return None
        rect = listing.visualItemRect(item)
        rect.setWidth(min(rect.width(), listing.fontMetrics().horizontalAdvance(word) + 5))
        if rect.contains(pos):
            return item, QRect(view.mapToGlobal(rect.topLeft()), rect.size())
        return None

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseMove and not event.buttons() and cfg.get(cfg.hoverPreview):
            target = self.target()
            item = target[0] if target else None
            if item is not self.item:
                self.timer.stop()
                self.item = item
                if item is not None:
                    self.timer.start()
        elif event.type() in (QEvent.Leave, QEvent.MouseButtonPress, QEvent.Hide):
            self.timer.stop()
            self.item = None
        elif event.type() == QEvent.ToolTip and cfg.get(cfg.hoverPreview) and self.target():
            return True
        return super().eventFilter(obj, event)

    def open(self):
        target = self.target()
        if target and target[0] is self.item and cfg.get(cfg.hoverPreview):
            self.preview(*target)


class VocabularyManager(QWidget):
    def __init__(self, page, parent):
        super().__init__(parent)
        self.page = page
        layout = QVBoxLayout(self)
        layout.addWidget(TitleLabel("Word preferences", self))
        note = CaptionLabel("Only words you choose appear here. Uncheck all options to remove a word.", self)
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
        self.kind = ComboBox(self)
        self.kind.addItems(["All preferences", "Exclusions", "Inclusions"])
        row.addWidget(self.kind)
        self.search = LineEdit(self)
        self.search.setPlaceholderText("Search by dictionary form")
        row.addWidget(self.search, 1)
        layout.addLayout(row)
        self.list = QListWidget(self)
        self.list.setMinimumHeight(132)
        self.popup = WordPopup(self)
        self.hover = ListWordHover(self.list, self.popup, lambda item: item.data(Qt.UserRole), self.preview)
        self.ticket = 0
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
        self.kind.currentIndexChanged.connect(self.refresh)
        self.language.currentIndexChanged.connect(self.refresh)
        self.search.textChanged.connect(self.refresh)
        cfg.exclusions.valueChanged.connect(self.refresh)
        self.refresh()

    def preview(self, item, rect):
        from .workspace import definition_html
        code = self.language.currentData()
        module = MODULES.get(code)
        key = item.data(Qt.UserRole)
        if not key or not hasattr(module, "lookup"):
            return
        self.ticket += 1
        ticket = self.ticket

        def query():
            entry = module.lookup_key(key) if hasattr(module, "lookup_key") else lookup_word(module, key, 0)
            if entry and entry.key == key:
                return entry
            return Definition(key, (), (), language=code, key=key, end=len(key))

        def ready(entry):
            if ticket != self.ticket or not cfg.get(cfg.hoverPreview) or not entry or entry.key != key:
                return
            current = self.hover.target()
            if not current or current[0] is not item or QApplication.widgetAt(QCursor.pos()) is not self.list.viewport():
                return
            dim = "#abb1c9" if isDarkTheme() else "#68718a"
            self.popup.present(self.list, entry, definition_html(entry, 14, dim, True), current[1])

        run_async(query, ready, self)

    def hideEvent(self, event):
        self.ticket += 1
        self.hover.cancel()
        super().hideEvent(event)

    def refresh(self, *_):
        self.ticket += 1
        code = self.language.currentData()
        active = self.popup.checks.key if self.popup.isVisible() and self.popup.checks.code == code else None
        keep = False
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
            if not flags & (7, 3, 4)[self.kind.currentIndex()]:
                continue
            labels = [text for bit, text in ((1, "Translation hidden"), (4, "Translate more often"), (2, title + " hidden")) if flags & bit]
            item = QListWidgetItem(key + "     ·     " + " + ".join(labels))
            item.setData(Qt.UserRole, key)
            self.list.addItem(item)
            if key == active:
                keep = True
            if key == selected:
                self.list.setCurrentItem(item)
        if not keep:
            self.hover.cancel()
        if not self.list.currentItem():
            self.choose(None)
        if not self.list.count():
            empty = QListWidgetItem("No matching words" if query or self.kind.currentIndex() else "No preferences for this language")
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
        if QMessageBox.question(self, "Reset word preferences",
                                f"Remove all word preferences for {self.language.currentText()}, including hidden search results?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.page.set_exclusion(self.language.currentData(), None, 0)
