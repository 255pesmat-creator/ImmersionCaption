"""Dockable views of the existing immersion session. Layouts contain no caption text."""
from __future__ import annotations

from html import escape

from PySide6.QtCore import QRect, QMimeData, QEvent, QPointF, QByteArray, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QTextFormat, QFontInfo, QTextCursor, QCursor, QColor, QFont
from PySide6.QtWidgets import (QApplication, QDockWidget, QHBoxLayout, QInputDialog,
                               QLabel, QMainWindow, QMessageBox, QScrollArea, QSizePolicy, QSpinBox,
                               QTextBrowser, QToolTip, QToolButton, QVBoxLayout, QWidget)
from qfluentwidgets import (CaptionLabel, CheckBox, ComboBox, PushButton, TogglePushButton,
                            isDarkTheme)

from ..config import cfg
from .pronunciation import ListenButton
from ..immersion.contracts import SourceLine
from ..immersion.languages import MODULES, resolve
from .async_utils import run_async
from .exclusions import ExclusionChecks, WordPopup
from .annotations import AnnotationCache, ReadingObject, BASE

FEEDS = ("original", "mixed", "english")
TITLES = dict(original="Original captions", mixed="Immersion", english="English",
              summary="Discussion summary", dictionary="Dictionary", history="Transcript history")
PRESETS = ("Standard", "Discussion", "Parallel", "Study", "Floating", "Minimal")
SIZES = dict(original=22, mixed=28, english=21, summary=15, dictionary=17, history=16)
LEFT, RIGHT = Qt.LeftDockWidgetArea, Qt.RightDockWidgetArea
ALIGN = ("left", "center", "right")


def make_tool(parent, glyph, help_text, callback):
    button = QToolButton(parent)
    button.setText(glyph)
    button.setAccessibleName(help_text)
    button.setToolTip(help_text)
    button.setFixedSize(28, 26)
    button.clicked.connect(callback)
    return button


def source_target(line, index):
    """Translate display offsets back to original characters, including multiword hints."""
    source = getattr(line, "source", "") or line
    shift = 0
    for (start, end), pick in zip(getattr(line, "spans", ()), getattr(line, "picks", ())):
        if index < start:
            break
        if index < end:
            return source, pick.token.start, pick
        shift = pick.token.end - end
    return source, index + shift, None


def definition_html(entry, size, dim, preview=False):
    defaults = getattr(MODULES.get(entry.language), "reading_defaults", {})
    settings = cfg.get(cfg.readings)
    readings = "".join(f"<br>{escape(value)}" for label, value in entry.pronunciations
                       if settings.get(f"{entry.language}.{label}", defaults.get(label, True)))
    detail = " · ".join(escape(x) for x in (entry.lemma if entry.lemma != entry.word else "", entry.pos) if x)
    senses = entry.meanings
    if len(senses) > 1 and senses[0] in senses[1].split("; "):
        senses = senses[1:]
    if preview:
        senses = tuple(value if len(value) <= 84 else value[:81]+"…" for value in senses[:2])
    gloss = "<br>".join(escape(x) for x in senses) or "No definition in this pack."
    return (f'<b style="font-size:{size+5}px">{escape(entry.word)}</b>　'
            f'<span style="color:{dim}">{detail}</span>{readings}<p>{gloss}</p>')


class LookupBrowser(QTextBrowser):
    """Resolve the exact glyph on demand. No extra segmentation during playback."""
    lines = ()

    def target_at(self, point):
        doc = self.document()
        pos = doc.documentLayout().hitTest(QPointF(point.x() + self.horizontalScrollBar().value(),
                                                   point.y() + self.verticalScrollBar().value()), Qt.ExactHit)
        if pos < 0:
            return None
        block = doc.findBlock(pos)
        if not block.isValid() or block.blockNumber() >= len(self.lines):
            return None
        line = self.lines[block.blockNumber()]
        # QTextDocument positions count UTF-16 units, whereas pack offsets count characters.
        prefix = block.text().encode("utf-16-le")[:2*(pos-block.position())]
        index = len(prefix.decode("utf-16-le", errors="ignore"))
        if hasattr(self, "readings"):
            index += sum(delta for start, delta in self.readings.offsets.get(block.blockNumber(), ()) if index > start)
        if index < len(line) and not line[index].isspace():
            return source_target(line, index)

    def __init__(self, parent):
        super().__init__(parent)
        self.emphasis = []
        self.hover_word = None
        self.boundaries = None
        self.segmenting = False
        self.setMouseTracking(True)
        self.hover_timer = QTimer(self)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self.preview)

    def viewportEvent(self, event):
        if event.type() == QEvent.ToolTip and self.lines:
            return True
        if event.type() == QEvent.MouseMove and self.lines and not event.buttons():
            self.emphasize_at(event.position().toPoint())
        elif event.type() in (QEvent.Leave, QEvent.MouseButtonPress, QEvent.Hide) and hasattr(self, "hover_timer"):
            self.clear_emphasis()
        return super().viewportEvent(event)

    def clear_emphasis(self):
        self.hover_timer.stop()
        self.hover_word = None
        if self.emphasis:
            cursor = QTextCursor(self.document())
            cursor.beginEditBlock()
            for a, b, fmt in self.emphasis:
                cursor.setPosition(a)
                cursor.setPosition(b, QTextCursor.KeepAnchor)
                cursor.setCharFormat(fmt)
            cursor.endEditBlock()
            self.emphasis.clear()

    def emphasize_at(self, point):
        target = self.target_at(point)
        if not target or self.textCursor().hasSelection():
            self.clear_emphasis()
            return
        text, index, pick = target
        panel = self.parentWidget()
        provider = resolve(getattr(text, "language", None) or panel.owner.page.profile, text)
        if not provider:
            self.clear_emphasis()
            return
        if pick:
            span = pick.token.start, pick.token.end
        elif self.boundaries and self.boundaries[:2] == (provider.code, text):
            span = next(((a,b) for a,b in self.boundaries[2] if a <= index < b), None)
            if not span:
                self.clear_emphasis()
                return
        else:
            span = index, index+1
            if hasattr(provider, "hover_words") and not self.segmenting:
                self.segmenting = True

                def ready(words):
                    self.segmenting = False
                    self.boundaries = provider.code, text, words
                    if self.lines and self.viewport().underMouse() and self.isVisible() and not QApplication.mouseButtons():
                        self.emphasize_at(self.viewport().mapFromGlobal(QCursor.pos()))

                run_async(lambda: provider.hover_words(str(text)), ready, self, lambda _: ready(()))
        row = self.cursorForPosition(point).blockNumber()
        word = (row, span, bool(pick))
        if word == self.hover_word:
            return
        self.clear_emphasis()
        self.hover_word = word
        self.word_rect(point, *span, emphasize=True)
        if cfg.get(cfg.hoverPreview):
            self.hover_timer.start(300)

    def preview(self):
        if not cfg.get(cfg.hoverPreview) or not self.isVisible() or not self.viewport().underMouse() or self.textCursor().hasSelection():
            return
        target = self.target_at(self.viewport().mapFromGlobal(QCursor.pos()))
        if target:
            self.parentWidget().lookup(target, QCursor.pos())

    def word_rect(self, point, start, end, emphasize=False):
        hit = self.document().documentLayout().hitTest(QPointF(
            point.x()+self.horizontalScrollBar().value(), point.y()+self.verticalScrollBar().value()), Qt.ExactHit)
        cursor = self.textCursor()
        cursor.setPosition(max(0, hit))
        block = cursor.block()
        row = block.blockNumber()
        line = self.lines[row]
        # Map each display character back through English replacements and ruby objects.
        offsets = self.readings.offsets.get(row, ()) if hasattr(self, "readings") else ()
        first = last = None
        shift = units = 0
        extras = dict(offsets)
        for i, char in enumerate(block.text()):
            index = i + shift
            shift += extras.get(i, 0)
            if index >= len(line):
                break
            offset = source_target(line, index)[1]
            if start <= offset < end:
                if first is None:
                    first = units
                last = units + (2 if ord(char) > 65535 else 1)
            units += 2 if ord(char) > 65535 else 1
        if first is None:
            return QRect(QCursor.pos(), QCursor.pos())
        cursor.setPosition(block.position()+first)
        left = self.cursorRect(cursor)
        cursor.setPosition(block.position()+last, QTextCursor.KeepAnchor)
        right = self.cursorRect(cursor)
        if emphasize:
            # Preserve each fragment, including link targets and inline reading objects.
            fragment = block.begin()
            while not fragment.atEnd():
                run = fragment.fragment()
                a = max(cursor.selectionStart(), run.position())
                b = min(cursor.selectionEnd(), run.position()+run.length())
                if a < b:
                    self.emphasis.append((a, b, run.charFormat()))
                fragment += 1
            cursor.beginEditBlock()
            for a, b, original in self.emphasis:
                cursor.setPosition(a)
                cursor.setPosition(b, QTextCursor.KeepAnchor)
                fmt = cursor.charFormat()
                px = original.font().pixelSize()
                if px <= 0:
                    px = QFontInfo(original.font()).pixelSize()
                fmt.setProperty(QTextFormat.FontPixelSize, px + max(1, round(px*.06)))
                fmt.setFontWeight(QFont.Bold)
                fmt.clearBackground()
                cursor.setCharFormat(fmt)
            cursor.endEditBlock()
        rect = left.united(right)
        if left.top() != right.top():
            rect = self.cursorRect(self.cursorForPosition(point)).adjusted(-16, 0, 16, 0)
        return QRect(self.viewport().mapToGlobal(rect.topLeft()), rect.size())

    def mouseReleaseEvent(self, event):
        point = event.position().toPoint()
        if (event.button() == Qt.LeftButton and self.lines and not self.anchorAt(point)
                and not self.textCursor().hasSelection()):
            target = self.target_at(point)
            if target:
                self.parentWidget().lookup(target)
        super().mouseReleaseEvent(event)


class CaptionBrowser(LookupBrowser):
    """Center short feeds while following the newest line when space runs out."""

    def __init__(self, parent):
        super().__init__(parent)
        self.readings = ReadingObject(self)

    def createMimeDataFromSelection(self):
        data = super().createMimeDataFromSelection()
        cursor = self.textCursor()
        selected = cursor.selectedText()
        if "\ufffc" in selected:
            start = cursor.selectionStart()
            result = []
            for char in selected:
                start += 2 if ord(char) > 65535 else 1
                if char == "\ufffc":
                    cursor.setPosition(start)
                    char = cursor.charFormat().property(BASE) or char
                result.append(char)
            data = QMimeData()
            data.setText("".join(result).replace("\u2029", "\n"))
        return data

    def center_text(self):
        height = self.height() - 2 * self.frameWidth()
        top = max(0, int((height - self.document().size().height()) / 2))
        if self.viewportMargins().top() != top:
            self.setViewportMargins(0, top, 0, 0)
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.center_text()


class Panel(QDockWidget):
    def __init__(self, workspace, key):
        super().__init__(TITLES[key], workspace)
        self.owner = workspace
        self.key = key
        self.setObjectName("Immersion_" + key)
        self.setAllowedAreas(LEFT | RIGHT)
        self.setMinimumSize(184, 85)
        title = QWidget(self)
        title.setObjectName("panelTitle")
        row = QHBoxLayout(title)
        row.setContentsMargins(12, 4, 6, 1)
        row.setSpacing(3)
        self.label = QLabel(TITLES[key], title)
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.label, 1)
        row.addWidget(make_tool(title, "⋯", "Customize panel", lambda: workspace.edit(key)))
        self.detach = make_tool(title, "↗", "Float panel", self.flip)
        row.addWidget(self.detach)
        row.addWidget(make_tool(title, "×", "Hide panel", self.close))
        self.setTitleBarWidget(title)
        self.topLevelChanged.connect(self.update_header)
        self.text = CaptionBrowser(self) if key in FEEDS else LookupBrowser(self)
        self.text.setOpenLinks(False)
        self.text.setOpenExternalLinks(False)
        self.text.setFrameShape(QTextBrowser.NoFrame)
        self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.text.document().setDocumentMargin(11)
        self.text.anchorClicked.connect(self.inspect)
        self.text.setAccessibleName(TITLES[key])
        if key == "dictionary":
            body = QWidget(self)
            layout = QVBoxLayout(body)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            layout.addWidget(self.text, 1)
            self.listen = ListenButton(workspace.page, body)
            layout.addWidget(self.listen)
            self.checks = ExclusionChecks(workspace.page, body)
            layout.addWidget(self.checks)
            self.setWidget(body)
        else:
            self.setWidget(self.text)
        self.last_html = None
        self.lookups = {}
        self.update_header()

    def update_header(self, *_):
        editing = self.owner.editing
        floating = self.isFloating()
        movable = editing or floating
        flags = QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetFloatable
        if movable:
            flags |= QDockWidget.DockWidgetMovable
        self.setFeatures(flags)
        self.label.setText(("⠿  " if movable else "") + TITLES[self.key])
        self.titleBarWidget().setCursor(Qt.SizeAllCursor if movable else Qt.ArrowCursor)
        self.detach.setText("↙" if floating else "↗")
        self.detach.setToolTip("Dock panel" if floating else "Float panel")
        self.detach.setAccessibleName(self.detach.toolTip())

    def flip(self):
        self.setFloating(not self.isFloating())
        if self.isFloating():
            self.resize(max(385, min(670, self.width())), max(190, min(410, self.height())))
        self.owner.reconcile()

    def closeEvent(self, event):
        event.ignore()
        self.owner.toggle(self.key, False)

    def inspect(self, url):
        target = self.lookups.get(url.toString())
        if target:
            self.lookup(target)

    def lookup(self, target, hover=None):
        text, offset, pick = target
        ws = self.owner
        page = ws.page
        module = resolve(getattr(text, "language", None) or page.profile, text)
        if not module:
            return
        generation = page.generation
        if hover is None:
            ws.popup.dismiss()
            ws.request += 1
        ticket = ws.request

        def finish(entry):
            if ticket != ws.request or generation != page.generation or not ws.active:
                return
            if hover is not None:
                if cfg.get(cfg.hoverPreview) and entry and self.text.target_at(self.text.viewport().mapFromGlobal(QCursor.pos())) == target:
                    if self.text.isVisible() and self.text.viewport().underMouse():
                        ws.popup.present(self.text, entry, definition_html(entry, 14, ws.dim, True))
            elif entry:
                ws.definition = entry
                ws.toggle("dictionary", True)
                panel = ws.panels["dictionary"]
                panel.text.verticalScrollBar().setValue(0)
                panel.raise_()

        def failed(_):
            if hover is None and ticket == ws.request and generation == page.generation:
                QToolTip.showText(QCursor.pos(), "Dictionary unavailable. Check your language pack.", self.text)

        run_async(lambda: module.lookup(text, offset, pick), finish, self, failed)

    def set_html(self, markup, rows):
        if self.last_html == (markup, rows):
            return
        resume = self.text.hover_word is not None and self.text.viewport().underMouse()
        self.text.clear_emphasis()
        if self.owner.popup.browser is self.text:
            if not self.owner.popup.frameGeometry().contains(QCursor.pos()):
                self.owner.popup.dismiss()
        self.last_html = markup, rows
        scroll = self.text.verticalScrollBar()
        follow = self.key != "history" or scroll.value() >= scroll.maximum() - 3
        previous = scroll.value()
        self.text.setHtml(markup)
        if self.key in FEEDS:
            self.text.readings.apply(rows)
            self.text.center_text()
        else:
            scroll.setValue(scroll.maximum() if follow else previous)
        if resume and self.text.lines and not QApplication.mouseButtons():
            self.text.emphasize_at(self.text.viewport().mapFromGlobal(QCursor.pos()))


class Workspace(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.annotations = AnnotationCache(self)
        self.popup = WordPopup(self)
        cfg.hoverPreview.valueChanged.connect(self.hover_changed)
        self.editing = False
        self.active = False
        self.loading = True
        self.profile = None
        self.definition = None
        self.request = 0
        self.enabled = {"mixed"}
        self.styles = {}
        self.current = "Standard"
        self.picker = ComboBox(page)
        self.picker.setFixedWidth(139)
        self.summary = TogglePushButton("Summary", page)
        self.summary.setToolTip("Optional discussion panel. Preview only, no model running.")
        self.edit_button = TogglePushButton("Edit", page)
        self.edit_button.setToolTip("Edit layout and save presets")
        self.edit_button.toggled.connect(self.set_editing)
        self.summary.toggled.connect(lambda on: self.toggle("summary", on))
        self.picker.currentIndexChanged.connect(self.choose)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.docks = QMainWindow(self, Qt.Widget)
        self.docks.setWindowFlags(Qt.Widget)
        self.docks.setObjectName("dockSurface")
        self.docks.setDockOptions(QMainWindow.AllowNestedDocks)
        self.docks.setDockNestingEnabled(True)
        layout.addWidget(self.docks, 1)
        self.panels = {k: Panel(self, k) for k in TITLES}
        for key, panel in self.panels.items():
            self.docks.addDockWidget(LEFT if key in FEEDS else RIGHT, panel, Qt.Vertical)
            panel.hide()
        self.editor = QScrollArea(self)
        self.editor.setWidgetResizable(True)
        self.editor.setFixedWidth(232)
        self.editor.setFrameShape(QScrollArea.NoFrame)
        self.editor.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        contents = QWidget()
        contents.setObjectName("editPane")
        form = QVBoxLayout(contents)
        form.setContentsMargins(10, 10, 14, 10)
        form.setSpacing(6)
        self.editor.setWidget(contents)
        layout.addWidget(self.editor)
        self.editor.hide()
        form.addWidget(QLabel("<b>Edit layout</b>"))
        hint = CaptionLabel("Drag a panel header to reposition it. Drag a divider to resize.", contents)
        hint.setWordWrap(True)
        form.addWidget(hint)
        self.checks = {}
        for key, title in TITLES.items():
            self.checks[key] = check = CheckBox(title, contents)
            check.toggled.connect(lambda on, k=key: self.toggle(k, on))
            form.addWidget(check)
        self.target = ComboBox(contents)
        for title in TITLES.values():
            self.target.addItem(title)
        self.target.setCurrentIndex(1)
        self.target.currentIndexChanged.connect(self.show_style)
        form.addSpacing(4)
        form.addWidget(QLabel("<b>Panel appearance</b>"))
        form.addWidget(self.target)
        self.size_box, self.line_box = QSpinBox(), QSpinBox()
        self.size_box.setRange(12, 54)
        self.size_box.setSuffix(" px")
        self.line_box.setRange(0, 6)
        for name, box in [("Text size", self.size_box), ("Prior lines", self.line_box)]:
            row = QHBoxLayout()
            row.addWidget(QLabel(name), 1)
            row.addWidget(box)
            form.addLayout(row)
            box.valueChanged.connect(self.change_style)
        self.align = ComboBox(contents)
        self.align.addItems([s.title() for s in ALIGN])
        self.align.currentIndexChanged.connect(self.change_style)
        form.addWidget(self.align)
        form.addStretch()
        for name, action in [("Save layout as…", self.save_named), ("Reset to standard", lambda: self.apply("Standard"))]:
            button = PushButton(name, contents)
            button.clicked.connect(action)
            form.addWidget(button)
        self.forget = PushButton("Delete saved layout", contents)
        self.forget.clicked.connect(self.delete_named)
        form.addWidget(self.forget)
        page.display.changed.connect(self.draw)
        self.loading = False
        self.theme()

    def theme(self):
        dark = isDarkTheme()
        self.ink = "#f1f1fb" if dark else "#202338"
        self.dim = "#abb1c9" if dark else "#68718a"
        self.accent = "#bfb6ff" if dark else "#5545c5"
        self.wash = "#38325c" if dark else "#eeebff"
        bg = "#222533" if dark else "#ffffff"
        edge = "#41445b" if dark else "#dfe3ef"
        self.setStyleSheet(f"""
            QMainWindow#dockSurface, QScrollArea {{ background: transparent; }}
            QMainWindow::separator {{ background: transparent; width: 8px; height: 8px; }}
            QMainWindow::separator:hover {{ background: {self.accent}; }}
            QDockWidget, QWidget#editPane {{ background: {bg}; border-radius: 9px; }}
            QWidget#panelTitle {{ background: {bg}; border: 1px solid {edge}; border-bottom: none;
                border-top-left-radius: 9px; border-top-right-radius: 9px; }}
            QWidget#panelTitle QLabel {{ color: {self.dim}; font: 600 13px "Segoe UI"; }}
            QWidget#panelTitle QToolButton {{ color: {self.dim}; border: none; font-size: 17px; }}
            QWidget#panelTitle QToolButton:hover {{ color: {self.accent}; background: {self.wash}; }}
            QTextBrowser {{ color:{self.ink}; background:{bg}; border:1px solid {edge};
                border-top:none; border-bottom-left-radius:9px; border-bottom-right-radius:9px; }}
            QWidget#editPane QLabel, QSpinBox {{color:{self.ink};}}
            QSpinBox {{background:{bg}; border:1px solid {edge}; padding:4px;}}
        """)
        for panel in self.panels.values():
            panel.text.document().setDefaultFont(QFont(self.page.live.view.font_.family()))
            panel.last_html = None
        self.draw()

    def set_editing(self, on):
        self.editing = on
        if on:
            self.page.compact.setChecked(False)
        self.editor.setVisible(on)
        self.edit_button.setText("Done" if on else "Edit")
        for panel in self.panels.values():
            panel.update_header()
        self.show_style()
        if not on:
            self.persist()

    def edit(self, key):
        self.edit_button.setChecked(True)
        self.target.setCurrentIndex(list(TITLES).index(key))
        self.editor.ensureWidgetVisible(self.target)

    def target_key(self):
        return list(TITLES)[self.target.currentIndex()]

    def style_for(self, key):
        default = 2 if key == "mixed" else 1
        value = self.styles.get(key)
        if (isinstance(value, list) and len(value) == 3 and all(type(v) is int for v in value)
                and 12 <= value[0] <= 54 and 0 <= value[1] <= 6 and value[2] in range(3)):
            return value
        return [SIZES[key], default, 0]

    def show_style(self, *_):
        key = self.target_key()
        size, lines, align = self.style_for(key)
        with QSignalBlocker(self.size_box), QSignalBlocker(self.line_box), QSignalBlocker(self.align):
            self.size_box.setValue(size)
            self.line_box.setValue(lines)
            self.align.setCurrentIndex(align)
            self.line_box.setEnabled(key in FEEDS)

    def change_style(self, *_):
        self.styles[self.target_key()] = [self.size_box.value(), self.line_box.value(), self.align.currentIndex()]
        self.draw()

    def toggle(self, key, on):
        if self.loading:
            return
        if key in FEEDS:
            getattr(self.page, key).setChecked(on)
        elif on:
            self.enabled.add(key)
        else:
            if key == "dictionary":
                self.request += 1
            self.enabled.discard(key)
        self.reconcile()

    def reconcile(self):
        if self.loading:
            return
        for key in FEEDS:
            if getattr(self.page, key).isChecked():
                self.enabled.add(key)
            else:
                self.enabled.discard(key)
        with QSignalBlocker(self.summary):
            self.summary.setChecked("summary" in self.enabled)
        for key, panel in self.panels.items():
            with QSignalBlocker(self.checks[key]):
                self.checks[key].setChecked(key in self.enabled)
            # A floating dock is its own window. Hide it outside the immersion page.
            show = key in self.enabled and (self.active or not panel.isFloating())
            if show and panel.isFloating() and panel.isHidden():
                self.keep_on_screen(panel)
            panel.setVisible(show)
        self.draw()

    @staticmethod
    def keep_on_screen(panel):
        title = panel.frameGeometry()
        title.setHeight(30)
        if not any(screen.availableGeometry().intersected(title).width() >= 90 for screen in QApplication.screens()):
            area = QApplication.primaryScreen().availableGeometry()
            panel.move(area.left() + 60, area.top() + 70)

    def activate(self, active):
        self.active = active
        if not active:
            self.popup.dismiss()
            self.request += 1
        self.reconcile()

    def snapshot(self):
        return {"panels": sorted(self.enabled), "styles": dict(self.styles),
                "state": bytes(self.docks.saveState(1).toBase64()).decode("ascii"),
                "name": self.current, "compact": self.page.compact.isChecked()}

    def persist(self):
        if self.profile and not self.loading:
            records = dict(cfg.get(cfg.workspaces))
            records[self.profile] = self.snapshot()
            cfg.set(cfg.workspaces, records)

    def save_named(self):
        text, ok = QInputDialog.getText(self, "Save layout", "Layout name")
        name = text.strip()[:44]
        if not ok or not name:
            return
        saved = dict(cfg.get(cfg.savedLayouts))
        # Keep presets immutable and give repeated names distinct slots.
        base = name
        n = 2
        while name in saved or name in PRESETS:
            name = f"{base} ({n})"
            n += 1
        self.current = name
        saved[name] = self.snapshot()
        cfg.set(cfg.savedLayouts, saved)
        self.refresh_picker()
        self.persist()

    def delete_named(self):
        saved = dict(cfg.get(cfg.savedLayouts))
        if self.current not in saved:
            return
        if QMessageBox.question(self, "Delete saved layout", f"Delete the saved copy of {self.current}? "
                                "Your current panels will stay in place.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        del saved[self.current]
        cfg.set(cfg.savedLayouts, saved)
        self.current = "Standard"
        self.refresh_picker()
        self.persist()

    def refresh_picker(self):
        self.names = list(PRESETS) + list(cfg.get(cfg.savedLayouts))
        self.forget.setVisible(self.current in cfg.get(cfg.savedLayouts))
        if hasattr(self.page, "layout_button"):
            self.page.layout_button.setText("Layout · " + self.current[:20] + "  ▾")
        with QSignalBlocker(self.picker):
            self.picker.clear()
            self.picker.addItems(self.names)
            self.picker.setCurrentIndex(self.names.index(self.current) if self.current in self.names else 0)

    def choose(self, index):
        if index >= 0 and not self.loading:
            name = self.names[index]
            self.apply(name, cfg.get(cfg.savedLayouts).get(name))

    def restore_profile(self, code):
        self.profile = code
        record = cfg.get(cfg.workspaces).get(code)
        name = record.get("name") if isinstance(record, dict) else None
        self.apply(name if isinstance(name, str) else "Standard", record, keep_feeds=True)

    def apply(self, name, record=None, keep_feeds=False):
        self.loading = True
        self.popup.dismiss()
        self.current = name
        self.definition = None
        self.request += 1
        self.styles = {}
        self.enabled = {"mixed", "english"}
        if name in ("Discussion", "Floating"):
            self.enabled.add("summary")
        if name in ("Study", "Floating"):
            self.enabled.add("dictionary")
        if name == "Study":
            self.enabled.update(("original", "history"))
            self.styles = {"original": [20, 0, 0], "mixed": [25, 1, 0], "english": [19, 0, 0]}
        if name == "Minimal":
            self.enabled = {"mixed"}
            self.styles = {"mixed": [26, 0, 0]}
        for panel in self.panels.values():
            panel.hide()
            if panel.isFloating():
                panel.setFloating(False)
            self.docks.removeDockWidget(panel)
        for key, panel in self.panels.items():
            right = key not in FEEDS or (name == "Parallel" and key == "english")
            self.docks.addDockWidget(RIGHT if right else LEFT, panel, Qt.Vertical)
            panel.hide()
        if isinstance(record, dict):
            encoded = record.get("state")
            if isinstance(encoded, str) and len(encoded) < 65536:
                self.docks.restoreState(QByteArray.fromBase64(encoded.encode("ascii", "ignore")), 1)
            if isinstance(record.get("styles"), dict):
                self.styles = dict(record["styles"])
            if isinstance(record.get("panels"), list):
                self.enabled = {k for k in TITLES if k in record["panels"]}
        elif name == "Floating":
            screen = self.screen().availableGeometry()
            for i, key in enumerate(("summary", "dictionary")):
                panel = self.panels[key]
                panel.setFloating(True)
                panel.resize(365, 220)
                panel.move(screen.right()-398, screen.top()+65+i*245)
        if not keep_feeds:
            if not self.enabled.intersection(FEEDS):
                self.enabled.add("mixed")
            for key in FEEDS:
                button = getattr(self.page, key)
                with QSignalBlocker(button):
                    button.setChecked(key in self.enabled)
        self.page.compact.setChecked(bool(record.get("compact")) if isinstance(record, dict) else name == "Minimal")
        self.refresh_picker()
        self.loading = False
        self.show_style()
        if not keep_feeds:
            self.page.english.toggled.emit(self.page.english.isChecked())
        self.reconcile()
        if not record:
            QTimer.singleShot(0, self.balance)
        if not keep_feeds:
            self.persist()

    def balance(self):
        if not self.active:
            return
        for area in (LEFT, RIGHT):
            group = [d for k, d in self.panels.items() if k in self.enabled
                     and self.docks.dockWidgetArea(d) == area and not d.isFloating()]
            if len(group) > 1:
                sizes = {"original": 22, "mixed": 44, "english": 30, "dictionary": 32, "history": 45}
                self.docks.resizeDocks(group, [sizes.get(d.key, 35)*10 for d in group], Qt.Vertical)
        right = next((p for k,p in self.panels.items() if k in self.enabled and
                      self.docks.dockWidgetArea(p) == RIGHT and not p.isFloating()), None)
        if right and "mixed" in self.enabled:
            w = self.docks.width()
            ratio = .5 if self.current == "Parallel" else .62
            self.docks.resizeDocks([self.panels["mixed"], right], [int(ratio*w), int((1-ratio)*w)], Qt.Horizontal)

    def hover_changed(self, enabled):
        if not enabled:
            self.popup.dismiss()
            for panel in self.panels.values():
                panel.text.hover_timer.stop()

    def shutdown(self):
        self.popup.dismiss()
        self.persist()
        self.active = False
        for panel in self.panels.values():
            if panel.isFloating():
                panel.hide()

    def marked(self, line, links):
        result, cursor = "", 0
        for (start, end), pick in zip(getattr(line, "spans", ()), getattr(line, "picks", ())):
            result += escape(line[cursor:start])
            ref = f"word:{len(links)}"
            links[ref] = source_target(line, start)
            result += (f'<a href="{ref}" style="text-decoration:none;'
                       f'color:{self.accent};background-color:{self.wash}">{escape(line[start:end])}</a>')
            cursor = end
        return result + escape(line[cursor:])

    def draw(self):
        if self.loading or not self.active:
            return
        page = self.page
        source = page.live.captions
        self.annotations.begin()
        for key in self.enabled:
            panel = self.panels[key]
            size, prior, align = self.style_for(key)
            links = {}
            rows = []
            if key in FEEDS:
                fallback = key == "english" and not page.supported and not self.enabled.intersection(("original", "mixed"))
                feed = page.display.original if fallback else getattr(page.display, key)
                finals, partial = feed.last_lines(prior + 1)
                lines = finals + ([partial] if partial else [])
                panel.text.lines = lines if key != "english" or fallback else ()
                parts = []
                for i, line in enumerate(lines):
                    if key != "english":
                        rows.append(self.annotations.spans(line, key))
                    age = len(lines)-1-i
                    px = max(12, int(size * (1, .79, .68)[min(age, 2)]))
                    color = page.live.view.final_color.name() if not age else self.dim
                    if age > 1:
                        ink = QColor(self.dim)
                        bg = QColor("#222533" if isDarkTheme() else "#ffffff")
                        color = QColor(*[(a+b)//2 for a,b in zip(ink.getRgb()[:3], bg.getRgb()[:3])]).name()
                    value = self.marked(line, links) if not age else escape(line)
                    parts.append(f'<p style="white-space:pre-wrap;margin:0 0 4px;color:{color};font-size:{px}px;'
                                 f'font-weight:{600 if not age else 400}">{value}</p>')
                body = "".join(parts)
                if key == "english" and not page.supported and not (fallback and lines):
                    body = "Select a multilingual model that supports English translation."
                if not body:
                    body = ("Waiting for a completed translation…" if key == "english" and source.finals
                            else page.live.view.placeholder or "Waiting for speech…")
                    body = f'<span style="color:{self.dim};font-size:15px">{escape(body)}</span>'
            elif key == "summary":
                body = (f'<b style="color:{self.accent}">PREVIEW</b><h3>Discussion summary</h3>'
                        'This space is reserved for conversation context, key points and vocabulary.'
                        '<p>Summarization is unavailable in this version. No additional model is running.</p>')
            elif key == "dictionary":
                if self.definition:
                    panel.listen.bind(self.definition)
                    panel.checks.bind(self.definition.language, self.definition.key)
                    body = definition_html(self.definition, size, self.dim)
                else:
                    panel.listen.bind(None)
                    panel.checks.hide()
                    body = "Hover over a source word for a preview. Click to keep its definition here."
            else:
                if page.freeze.isChecked() and source.finals:
                    continue
                first = source.final_count - len(source.finals) + 1
                panel.text.lines = [SourceLine(t, page.modules.get(n))
                                    for n, t in enumerate(source.finals, first)]
                body = "".join(f'<p style="white-space:pre-wrap">{escape(t)}</p>' for t in source.finals) or "Completed captions appear here."
            panel.lookups = links
            panel.set_html(f'<div align="{ALIGN[align]}" style="color:{self.ink};font-size:{size}px">{body}</div>', rows)
        self.annotations.submit()

