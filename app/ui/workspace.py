"""Dockable views of the existing immersion session. Layouts contain no caption text."""
from __future__ import annotations

from html import escape
from time import monotonic

from PySide6.QtCore import QSize, QRect, QMimeData, QEvent, QPointF, QByteArray, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QPainter, QTextCursor, QCursor, QColor, QFont
from PySide6.QtWidgets import (QApplication, QDockWidget, QHBoxLayout, QInputDialog,
                               QLabel, QMainWindow, QMessageBox, QScrollArea, QSizePolicy, QSpinBox,
                               QTextBrowser, QTextEdit, QToolTip, QToolButton, QVBoxLayout, QWidget)
from qfluentwidgets import (CaptionLabel, CheckBox, ComboBox, PushButton, TogglePushButton,
                            isDarkTheme)

from ..config import cfg, native
from .pronunciation import ListenButton
from .saved import SaveWord, bind_lines, store
from ..immersion.contracts import SourceLine
from ..immersion.languages import lookup_word, MODULES, resolve
from .async_utils import run_async
from .exclusions import ExclusionChecks, WordPopup
from .annotations import AnnotationCache, ReadingObject, BASE, OBJECT, paint_emphasis

FEEDS = ("original", "mixed", "english")
TITLES = dict(original="Original captions", mixed="Immersion", english=native.name,
              summary="Discussion summary", dictionary="Dictionary", history="Transcript history")
MEDIA = dict(video="Video", transport="File playback", timeline="Playback timeline")
PANEL_NAMES = {**TITLES, **MEDIA}
PRESETS = ("Standard", "Discussion", "Parallel", "Study", "Floating", "Minimal", "Video", "Movie mode")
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
    hint = getattr(entry, "context_gloss", "")
    if hint:
        senses = tuple(s for s in senses if s != hint)
    elif len(senses) > 1 and senses[0] in senses[1].split("; "):
        senses = senses[1:]
    if preview:
        senses = tuple(value if len(value) <= 84 else value[:81]+"…" for value in senses[:1 if hint else 2])
    rows = [escape(x) for x in senses]
    if hint:
        rows.insert(0, f'<b>{escape(hint)}</b> <span style="color:{dim}">· in context</span>')
    gloss = "<br>".join(rows) or "No definition in this pack."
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
        self.hidden_hover = []
        self.spoken = []
        self.spoken_target = None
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
            # Native tool windows can send Leave while the pointer is still
            # on this word. Do not cancel the pending preview in that case.
            if event.type() != QEvent.Leave or not self.hover_word or not self.pointer_here():
                self.clear_emphasis()
        return super().viewportEvent(event)

    def clear_emphasis(self):
        self.hover_timer.stop()
        self.hover_word = None
        if self.emphasis:
            self.emphasis.clear()
            self.hidden_hover = []
            self.setExtraSelections(self.spoken)
            self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.emphasis:
            return
        painter = QPainter(self.viewport())
        try:
            painter.setClipRegion(event.region())
            for a, b, fmt in self.emphasis:
                if fmt.objectType() == OBJECT:
                    continue  # ReadingObject paints its base, leaving furigana unchanged.
                block = self.document().findBlock(a)
                layout = block.layout()
                origin = self.document().documentLayout().blockBoundingRect(block).topLeft()
                origin -= QPointF(self.horizontalScrollBar().value(), self.verticalScrollBar().value())
                painter.setPen(fmt.foreground().color())
                start, end = a-block.position(), b-block.position()
                while start < end:
                    line = layout.lineForTextPosition(start)
                    if not line.isValid():
                        break
                    stop = min(end, line.textStart()+line.textLength())
                    if stop <= start:
                        break
                    left = line.cursorToX(start)[0]
                    right = line.cursorToX(stop)[0]
                    c = QTextCursor(block)
                    c.setPosition(block.position()+start)
                    c.setPosition(block.position()+stop, QTextCursor.KeepAnchor)
                    paint_emphasis(painter, fmt.font(), c.selectedText(), origin.x()+min(left, right),
                                   origin.y()+line.y()+line.ascent(), abs(right-left))
                    start = stop
        finally:
            painter.end()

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
                    if self.lines and self.pointer_here() and self.isVisible() and not QApplication.mouseButtons():
                        self.emphasize_at(self.viewport().mapFromGlobal(QCursor.pos()))

                run_async(lambda: provider.hover_words(str(text)), ready, self, lambda _: ready(()))
        row = self.cursorForPosition(point).blockNumber()
        word = (row, span, bool(pick))
        if word == self.hover_word:
            if (cfg.get(cfg.hoverPreview) and not self.hover_timer.isActive()
                    and not panel.owner.popup.isVisible()):
                self.hover_timer.start(300)
            return
        self.clear_emphasis()
        self.hover_word = word
        self.word_rect(point, *span, emphasize=True)
        if cfg.get(cfg.hoverPreview):
            self.hover_timer.start(300)

    def pointer_here(self):
        # Enter/Leave state can be stale after native video and tool windows overlap.
        view = self.viewport()
        pos = QCursor.pos()
        if not view.isVisible() or not view.rect().contains(view.mapFromGlobal(pos)):
            return False
        hit = QApplication.widgetAt(pos)
        return hit is view or (hit is None and view.underMouse())

    def preview(self):
        if not cfg.get(cfg.hoverPreview) or not self.isVisible() or not self.pointer_here() or self.textCursor().hasSelection():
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
        first, last = self.source_range(block, start, end)
        if first is None:
            return QRect(QCursor.pos(), QCursor.pos())
        cursor.setPosition(block.position()+first)
        left = self.cursorRect(cursor)
        cursor.setPosition(block.position()+last, QTextCursor.KeepAnchor)
        right = self.cursorRect(cursor)
        return self.finish_rect(block, cursor, point, left, right, emphasize)

    def mark_spoken(self, target):
        if target == self.spoken_target:
            return
        self.spoken_target = target
        self.spoken = []
        if target:
            row, start, end = target
            block = self.document().findBlockByNumber(row)
            first, last = self.source_range(block, start, end)
            if first is not None:
                selection = QTextEdit.ExtraSelection()
                cursor = QTextCursor(block)
                cursor.setPosition(block.position()+first)
                cursor.setPosition(block.position()+last, QTextCursor.KeepAnchor)
                selection.cursor = cursor
                selection.format.setBackground(QColor(250, 181, 40, 115))
                self.spoken.append(selection)
        self.setExtraSelections(self.spoken + self.hidden_hover)

    def source_range(self, block, start, end):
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
        return first, last

    def finish_rect(self, block, cursor, point, left, right, emphasize):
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
            # Hide only the original glyphs. Extra selections do not alter document metrics.
            hidden = []
            for a, b, original in self.emphasis:
                if original.objectType() == OBJECT:
                    continue
                selection = QTextEdit.ExtraSelection()
                selection.cursor = QTextCursor(self.document())
                selection.cursor.setPosition(a)
                selection.cursor.setPosition(b, QTextCursor.KeepAnchor)
                selection.format.setForeground(QColor(Qt.transparent))
                hidden.append(selection)
            self.hidden_hover = hidden
            self.setExtraSelections(self.spoken + hidden)
            self.viewport().update()
        rect = left.united(right)
        if left.top() != right.top():
            rect = self.cursorRect(self.cursorForPosition(point)).adjusted(-16, 0, 16, 0)
        return QRect(self.viewport().mapToGlobal(rect.topLeft()), rect.size())

    def contextMenuEvent(self, event):
        panel = self.parentWidget()
        block = self.cursorForPosition(event.pos()).blockNumber()
        examples = getattr(self, "examples", ())
        if not 0 <= block < len(examples):
            return super().contextMenuEvent(event)
        example = examples[block]
        menu = self.createStandardContextMenu()
        menu.addSeparator()
        save = menu.addAction("Save sentence with audio" if example.pcm else "Save sentence")
        plain = menu.addAction("Save sentence without audio") if example.pcm else None
        replay = None
        if getattr(panel, "key", "") == "history":
            strip = panel.owner.page.playback
            start = dict(strip.available()).get(self.first_key + block)
            if start is not None:
                replay = menu.addAction("Replay this sentence")
                line = strip.timeline
        action = menu.exec(event.globalPos())
        if action and action in (save, plain):
            store(example, audio=action == save)
        elif action and action == replay and strip.timeline is line and start >= line.oldest * line.period:
            strip.command("sentence", start)
        menu.deleteLater()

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
        super().__init__(PANEL_NAMES[key], workspace)
        self.owner = workspace
        self.key = key
        self.setObjectName("Immersion_" + key)
        self.setAllowedAreas(Qt.AllDockWidgetAreas if key in MEDIA else LEFT | RIGHT)
        self.setMinimumSize(184, 85)
        title = QWidget(self)
        title.setObjectName("panelTitle")
        row = QHBoxLayout(title)
        row.setContentsMargins(12, 4, 6, 1)
        row.setSpacing(3)
        self.label = QLabel(PANEL_NAMES[key], title)
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.label, 1)
        if key == "summary":
            self.recap_refresh = make_tool(title, "↻", "Summarize heard captions", lambda: workspace.recap.request())
            self.recap_source = make_tool(title, "≡", "Show or hide source captions", lambda: workspace.recap.sources())
            row.addWidget(self.recap_refresh)
            row.addWidget(self.recap_source)
            self.recap_refresh.setEnabled(False)
            self.recap_source.setEnabled(False)
        row.addWidget(make_tool(title, "⋯", "Customize panel", lambda: workspace.edit(key)))
        self.detach = make_tool(title, "↗", "Float panel", self.flip)
        row.addWidget(self.detach)
        row.addWidget(make_tool(title, "×", "Hide panel", self.close))
        self.header = title
        self.setTitleBarWidget(title)
        self.topLevelChanged.connect(self.update_header)
        if key in MEDIA:
            self.text = None
            self.setMinimumSize(184, 30 if key == "transport" else 70)
            if key == "transport":
                self.slim_title = QWidget(self)
                self.slim_title.setFixedHeight(0)
                row.setContentsMargins(9, 0, 4, 0)
                for tool in title.findChildren(QToolButton):
                    tool.setFixedSize(24, 21)
            self.label.setTextFormat(Qt.PlainText)
            self.body = QVBoxLayout()
            self.body.setContentsMargins(0, 0, 0, 0)
            container = QWidget(self)
            container.setObjectName("playerBody")
            container.setLayout(self.body)
            self.setWidget(container)
            self.update_header()
            return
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
            self.save_word = SaveWord(body)
            layout.addWidget(self.save_word)
            self.checks = ExclusionChecks(workspace.page, body)
            layout.addWidget(self.checks)
            self.setWidget(body)
        else:
            self.setWidget(self.text)
        self.last_html = None
        self.lookups = {}
        self.update_header()

    def sizeHint(self):
        if self.key == "video":
            return QSize(560, 320)
        if self.key == "transport":
            return QSize(560, 55)
        if self.key == "timeline":
            return QSize(800, 78)
        return super().sizeHint()

    def update_header(self, *_):
        editing = self.owner.editing
        floating = self.isFloating()
        movable = editing or floating
        flags = QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetFloatable
        if movable:
            flags |= QDockWidget.DockWidgetMovable
        self.setFeatures(flags)
        title = PANEL_NAMES[self.key]
        if self.key == "transport" and self.owner.page.file_selected:
            title += "  ·  " + self.owner.page.media.path.name
        self.label.setText(("⠿  " if movable else "") + title)
        if self.key in ("video", "transport"):
            # The standard native frame provides Windows edge and corner resizing.
            if floating and self.titleBarWidget() is not None:
                self.setTitleBarWidget(None)
                self.header.hide()
            elif not floating and self.titleBarWidget() is None:
                self.setTitleBarWidget(self.header)
                self.header.show()
        if self.key == "transport":
            slim = getattr(self.owner, "stacked_media", False) and not editing and not floating
            if not floating:
                title_widget = self.slim_title if slim else self.header
                if self.titleBarWidget() is not title_widget:
                    self.setTitleBarWidget(title_widget)
                self.slim_title.setVisible(slim)
                self.header.setVisible(not slim)
            self.setMinimumHeight(32 if floating or slim else 52)
        self.header.setCursor(Qt.SizeAllCursor if movable else Qt.ArrowCursor)
        self.detach.setText("↙" if floating else "↗")
        self.detach.setToolTip("Dock panel" if floating else "Float panel")
        self.detach.setAccessibleName(self.detach.toolTip())

    def flip(self):
        if self.key in ("video", "transport") and not self.isFloating():
            self.setTitleBarWidget(None)
            self.header.hide()
        self.setFloating(not self.isFloating())
        if self.isFloating() and self.key == "video":
            self.resize(800, 450)
            self.owner.keep_on_screen(self)
        elif self.isFloating() and self.key == "transport":
            self.resize(530, 38)
            self.owner.keep_on_screen(self)
        elif self.isFloating():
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
            ws.dock_request += 1
        popup = ws.movie.popup if ws.movie and self is ws.movie.caption else ws.panel_popup
        dock_ticket = ws.dock_request
        ticket = ws.request

        def finish(entry):
            if ticket != ws.request or generation != page.generation or not ws.active:
                return
            if hover is not None:
                if not cfg.get(cfg.hoverPreview) or not entry or not self.text.hover_word or not self.text.pointer_here():
                    return
                current = self.text.target_at(self.text.viewport().mapFromGlobal(QCursor.pos()))
                if current and current[0] == text and current[2] == pick and (
                        current[1] == offset or entry.start <= current[1] < entry.end):
                    self.text.hover_timer.stop()
                    popup.present(self.text, entry, definition_html(entry, 14, ws.dim, True), source=current[0])
            elif entry and dock_ticket == ws.dock_request:
                ws.definition = entry
                ws.panels["dictionary"].save_word.bind(entry, text)
                ws.toggle("dictionary", True)
                panel = ws.panels["dictionary"]
                panel.text.verticalScrollBar().setValue(0)
                panel.raise_()

        def failed(_):
            if hover is None and dock_ticket == ws.dock_request and ticket == ws.request and generation == page.generation:
                QToolTip.showText(QCursor.pos(), "Dictionary unavailable. Check your language pack.", self.text)

        run_async(lambda: lookup_word(module, text, offset, pick), finish, self, failed)

    def set_html(self, markup, rows):
        if self.last_html == (markup, rows):
            return
        resume = self.text.hover_word is not None and self.text.pointer_here()
        self.text.clear_emphasis()
        if self.owner.popup.browser is self.text:
            if not self.owner.popup.frameGeometry().contains(QCursor.pos()):
                self.owner.popup.dismiss()
        self.last_html = markup, rows
        scroll = self.text.verticalScrollBar()
        follow = self.key != "history" or scroll.value() >= scroll.maximum() - 3
        previous = scroll.value()
        self.text.mark_spoken(None)
        self.text.setHtml(markup)
        if self.key in FEEDS:
            self.text.readings.apply(rows)
            self.text.center_text()
        else:
            scroll.setValue(scroll.maximum() if follow else previous)
        if resume and self.text.lines and not QApplication.mouseButtons():
            self.text.emphasize_at(self.text.viewport().mapFromGlobal(QCursor.pos()))


class VideoControls(QWidget):
    """A non-activating owned window can cover Qt's native video surface on Windows."""
    def __init__(self, panel, movie=None):
        super().__init__(movie or panel, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.movie = movie
        self.dictionary = movie.popup if movie else panel.owner.panel_popup
        self.dictionary.installEventFilter(self)
        self.setObjectName("videoControls")
        self.setWindowTitle("Video controls")
        self.row = QHBoxLayout(self)
        if movie is None:
            self.fullscreen = make_tool(self, "\u26f6", "Fullscreen (Movie mode)", panel.owner.open_movie)
            self.fullscreen.setFocusPolicy(Qt.NoFocus)
            self.row.addWidget(self.fullscreen)
        self.row.setContentsMargins(5, 3, 5, 3)
        self.poll = QTimer(self)
        self.poll.setInterval(60)
        self.poll.timeout.connect(self.track)
        self.last = None
        self.until = 0.

    def eventFilter(self, obj, event):
        # The dictionary is a non-modal Qt.Tool, invisible to activePopupWidget().
        if obj is self.dictionary and event.type() in (QEvent.Show, QEvent.Hide):
            self.last = QCursor.pos()
            self.until = 0.
            self.hide()
        return super().eventFilter(obj, event)

    def configure(self, media, dock, overlay):
        self.media = media
        if not overlay:
            self.poll.stop()
            self.hide()
            self.last = None
            if self.row.indexOf(media.transport) >= 0:
                dock.body.addWidget(media.transport)
                media.transport.show()
            return
        if self.row.indexOf(media.transport) < 0:
            self.row.insertWidget(0, media.transport, 1)
            media.transport.show()
        if not self.poll.isActive():
            self.poll.start()
        self.track()

    def track(self):
        if self.dictionary.isVisible() or (self.movie and self.movie.editing()):
            if self.movie:
                self.movie.hide_pointer(False)
                self.hide()
            return
        video = self.media.video
        window = video.window()
        pos = QCursor.pos()
        dragging = self.media.slider.isSliderDown() or self.media.volume.isSliderDown()
        if (not video.isVisible() or window.isMinimized() or QApplication.applicationState() != Qt.ApplicationActive
                or QApplication.activePopupWidget() or QApplication.activeModalWidget()
                or not (dragging or video.rect().contains(video.mapFromGlobal(pos)))):
            self.last = None
            if self.movie:
                self.movie.hide_pointer(False)
            self.hide()
            return
        now = monotonic()
        if pos != self.last or dragging or (self.isVisible() and self.geometry().contains(pos)):
            self.last = pos
            self.until = now + 2.2
        if self.movie:
            self.movie.hide_pointer(now >= self.until)
        if now >= self.until:
            self.hide()
            return
        width = min(1080 if self.movie else 900, video.width()-16)
        height = 63 if not self.media.preparing.isHidden() else 37
        corner = video.mapToGlobal(video.rect().bottomLeft())
        bounds = QRect(corner.x()+(video.width()-width)//2, corner.y()-height-9, width, height)
        if self.geometry() != bounds:
            self.setGeometry(bounds)
        if not self.isVisible():
            bg = "#282932" if isDarkTheme() else "#f6f7fa"
            self.setStyleSheet(f"#videoControls {{background-color:{bg};}}")
            self.show()


class Workspace(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.word_clock = QTimer(self)
        self.word_clock.setInterval(40)
        self.word_clock.timeout.connect(self.follow_speech)
        cfg.spokenHighlight.valueChanged.connect(self.follow_speech)
        self.annotations = AnnotationCache(self)
        self.movie = None
        self.panel_popup = WordPopup(self)
        cfg.hoverPreview.valueChanged.connect(self.hover_changed)
        self.editing = False
        self.active = False
        self.loading = True
        self.profile = None
        self.definition = None
        self.request = 0
        self.dock_request = 0
        self.enabled = {"mixed"}
        self.styles = {}
        self.current = "Standard"
        self.picker = ComboBox(page)
        self.picker.setFixedWidth(139)
        self.summary = TogglePushButton("Summary", page)
        self.summary.setToolTip("Show the discussion summary panel. Use the left checkbox to control the engine.")
        self.edit_button = TogglePushButton("Edit", page)
        self.edit_button.setToolTip("Edit layout and save presets")
        self.edit_button.toggled.connect(self.set_editing)
        self.summary.toggled.connect(lambda on: self.toggle("summary", on))
        self.picker.currentIndexChanged.connect(self.choose)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.docks = QMainWindow(self, Qt.Widget)
        self.docks.setWindowFlags(Qt.Widget)
        self.divider = None
        self.docks.setObjectName("dockSurface")
        self.docks.setDockOptions(QMainWindow.AllowNestedDocks)
        self.docks.setDockNestingEnabled(True)
        layout.addWidget(self.docks, 1)
        self.sized_media = set()
        self.media_keys = set(MEDIA) - {"timeline"}
        self.panels = {k: Panel(self, k) for k in PANEL_NAMES}
        self.video_layout = False
        self.stacked_media = False
        self.docks.installEventFilter(self)
        self.hover_controls = VideoControls(self.panels["video"])
        self.movie_pending = False
        self.panels["timeline"].body.addWidget(page.playback)
        for key, panel in self.panels.items():
            self.place(panel, key not in FEEDS)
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
        form.addWidget(QLabel("<b>Playback modules</b>"))
        for key in ("video", "transport"):
            check = self.checks[key] = CheckBox(MEDIA[key], contents)
            check.setToolTip("Appears when a compatible local file is open")
            check.toggled.connect(lambda on, k=key: self.toggle(k, on))
            form.addWidget(check)
        self.meter = self.checks["timeline"] = CheckBox("Playback timeline", contents)
        self.meter.setToolTip("Show progress and delay while buffered audio is running.")
        self.meter.setChecked(True)
        self.meter.toggled.connect(page.playback.set_enabled)
        self.meter.toggled.connect(lambda _: self.reconcile())
        self.meter.toggled.connect(lambda _: self.persist())
        form.addWidget(self.meter)
        self.crop = CheckBox("Fill video frame (crop)", contents)
        self.percent = CheckBox("Show volume percent", contents)
        self.percent.setChecked(True)
        self.jump = ComboBox(contents)
        self.jump.addItems(["Skip 5 seconds", "Skip 10 seconds", "Skip 15 seconds", "Skip 30 seconds"])
        self.jump.setCurrentIndex(1)
        for control in (self.crop, self.jump, self.percent):
            form.addWidget(control)
        self.crop.toggled.connect(self.media_style)
        self.percent.toggled.connect(self.media_style)
        self.jump.currentIndexChanged.connect(self.media_style)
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

    def place(self, panel, right):
        if self.stacked_media and panel.key in ("video", "transport"):
            self.docks.addDockWidget(LEFT, panel, Qt.Vertical)
        elif panel.key == "video":
            self.docks.addDockWidget(Qt.TopDockWidgetArea, panel)
        elif panel.key in MEDIA:
            self.docks.addDockWidget(Qt.BottomDockWidgetArea, panel, Qt.Horizontal)
        else:
            self.docks.addDockWidget(RIGHT if right else LEFT, panel, Qt.Vertical)

    def attach_player(self, player):
        for key, widget in (("video", player.video), ("transport", player.transport)):
            self.panels[key].body.addWidget(widget)
            widget.show()
        player.videoChanged.connect(lambda _: self.reconcile())
        self.media_style()

    def media_style(self, *_):
        if self.page.media:
            self.page.media.customize(self.crop.isChecked(), (5, 10, 15, 30)[self.jump.currentIndex()],
                                      self.percent.isChecked())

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
            QWidget#playerBody {{background:{bg}; border:1px solid {edge}; border-top:none;
                border-bottom-left-radius:9px; border-bottom-right-radius:9px;}}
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
            if panel.text is None:
                continue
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
        if key in MEDIA:
            self.editor.ensureWidgetVisible(self.checks[key])
            return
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
        if key == "timeline":
            self.meter.setChecked(on)
        elif key in MEDIA:
            if on:
                self.media_keys.add(key)
            else:
                self.media_keys.discard(key)
        elif key in FEEDS:
            getattr(self.page, key).setChecked(on)
        elif on:
            self.enabled.add(key)
        else:
            if key == "dictionary":
                self.dock_request += 1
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
        movie = self.movie
        if movie and (not self.page.file_selected or not self.active or not self.page.media.player.hasVideo()):
            movie.leave(False)
            movie = None
        if self.movie_pending and self.active and self.page.file_selected and self.page.media.player.hasVideo():
            self.open_movie()
            return
        for key, panel in self.panels.items():
            enabled = key in self.enabled
            if key == "timeline":
                enabled = self.meter.isChecked()
            elif key in MEDIA:
                enabled = key in self.media_keys
            with QSignalBlocker(self.checks[key]):
                self.checks[key].setChecked(enabled)
            if key == "timeline":
                enabled = enabled and self.page.playback.timeline is not None
            elif key in MEDIA:
                enabled = enabled and self.page.file_selected
                if key == "video":
                    enabled = enabled and self.page.media.player.hasVideo()
                if key == "transport" and self.video_layout and self.page.file_selected:
                    enabled = enabled or not self.page.media.player.hasVideo() or "video" not in self.media_keys
                if key == "transport" and enabled:
                    panel.update_header()

            # A floating dock is its own window. Hide it outside the immersion page.
            show = enabled and (self.active or not panel.isFloating()) and not (movie and key in ("video", "transport"))
            if show and panel.isFloating() and panel.isHidden():
                self.keep_on_screen(panel)
            panel.setVisible(show)
            if show and key in MEDIA and key not in self.sized_media and not panel.isFloating():
                self.sized_media.add(key)
                QTimer.singleShot(0, self.size_player)
        if self.page.media:
            overlay = (self.video_layout and self.active and self.page.file_selected
                       and self.page.media.player.hasVideo() and "video" in self.media_keys
                       and "transport" not in self.media_keys)
            bar = movie.bar if movie else self.hover_controls
            bar.configure(self.page.media, self.panels["transport"], bool(movie or overlay))
        self.draw()

    def eventFilter(self, obj, event):
        if obj is self.docks and self.stacked_media:
            kind = event.type()
            if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self.divider = None
                group = [self.panels[k] for k in ("video", "mixed", "transport")]
                if all(p.isVisible() and not p.isFloating() for p in group):
                    pos = event.position().toPoint()
                    for i in (0, 1):
                        upper, lower = group[i:i+2]
                        gap = lower.y() - upper.geometry().bottom() - 1
                        if (0 < gap <= 16 and upper.geometry().bottom() < pos.y() < lower.y()
                                and all(p.x() <= pos.x() <= p.geometry().right() for p in group)
                                and len({self.docks.dockWidgetArea(p) for p in group}) == 1):
                            self.divider = (group, i, pos.y(), [p.height() for p in group])
                            return True
            elif self.divider and kind in (QEvent.MouseMove, QEvent.MouseButtonRelease):
                if kind == QEvent.MouseMove and not event.buttons() & Qt.LeftButton:
                    self.divider = None
                    return super().eventFilter(obj, event)
                group, i, start, heights = self.divider
                # Qt normally takes space from the next dock when a neighbor hits its minimum.
                limits = [max(p.minimumHeight(), p.minimumSizeHint().height()) for p in group]
                delta = max(limits[i]-heights[i], min(heights[i+1]-limits[i+1],
                                                     round(event.position().y())-start))
                sizes = heights.copy()
                sizes[i] += delta
                sizes[i+1] -= delta
                self.docks.resizeDocks(group, sizes, Qt.Vertical)
                if kind == QEvent.MouseButtonRelease:
                    self.divider = None
                return True
            elif kind in (QEvent.Hide, QEvent.UngrabMouse, QEvent.WindowDeactivate):
                self.divider = None
        return super().eventFilter(obj, event)

    def size_player(self):
        # Give the controls one row, leaving most of the height for video and captions.
        if not self.active:
            return
        if self.stacked_media:
            panels = [self.panels[k] for k in ("video", "mixed", "transport")
                      if not self.panels[k].isHidden() and not self.panels[k].isFloating()]
            if panels and panels[0].key == "video":
                heights = [110 if p.key == "mixed" else 37 for p in panels[1:]]
                self.docks.resizeDocks(panels, [max(100, self.docks.height()-sum(heights)-6*len(heights)),
                                                 *heights], Qt.Vertical)
                return
        for key in ("transport", "timeline", "video"):
            panel = self.panels[key]
            if panel.isHidden() or panel.isFloating():
                continue
            area = self.docks.dockWidgetArea(panel)
            if area == Qt.BottomDockWidgetArea and key != "video":
                self.docks.resizeDocks([panel], [55 if key == "transport" else 82], Qt.Vertical)
            elif area == Qt.TopDockWidgetArea and key == "video":
                self.docks.resizeDocks([panel], [int(self.docks.height() * .48)], Qt.Vertical)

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
        return {"stackedMedia": self.stacked_media, "videoLayout": self.video_layout, "sizedMedia": sorted(self.sized_media), "media": sorted(self.media_keys), "crop": self.crop.isChecked(),
                "skip": self.jump.currentIndex(), "percent": self.percent.isChecked(),
                "timeline": self.meter.isChecked(), "panels": sorted(self.enabled), "styles": dict(self.styles),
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

    def open_movie(self):
        from .movie import Movie
        self.movie_pending = False
        if self.movie:
            self.movie.raise_()
            self.movie.activateWindow()
            return
        self.movie = Movie(self)
        self.movie.enter()
        self.reconcile()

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
        self.movie_pending = False
        if name == "Movie mode":
            self.refresh_picker()
            if self.page.file_selected and self.page.media.player.hasVideo():
                self.open_movie()
            else:
                self.movie_pending = True
                self.page.layout_button.setText("Movie mode · Open a video")
            return
        if self.movie:
            self.movie.leave(False)
        self.loading = True
        self.popup.dismiss()
        self.divider = None
        self.current = name
        self.video_layout = name == "Video" or bool(isinstance(record, dict) and record.get("videoLayout"))
        self.stacked_media = (self.video_layout or name == "Minimal"
                              or bool(isinstance(record, dict) and record.get("stackedMedia")))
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
        if name == "Video":
            self.enabled = {"mixed"}
            self.styles = {"mixed": [24, 0, 1]}
        if name == "Minimal":
            self.enabled = {"mixed"}
            self.styles = {"mixed": [26, 0, 0]}
        for panel in self.panels.values():
            panel.hide()
            if panel.isFloating():
                panel.setFloating(False)
            self.docks.removeDockWidget(panel)
        order = sorted(self.panels, key=lambda k: self.stacked_media and k != "video")
        for key in order:
            panel = self.panels[key]
            right = key not in FEEDS or (name == "Parallel" and key == "english")
            self.place(panel, right)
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
        options = record if isinstance(record, dict) else {}
        sized = options.get("sizedMedia")
        self.sized_media = {k for k in MEDIA if isinstance(sized, list) and k in sized}
        keys = options.get("media")
        self.media_keys = {k for k in MEDIA if k != "timeline" and (not isinstance(keys, list) or k in keys)}
        upgrade_minimal = name == "Minimal" and "stackedMedia" not in options
        if upgrade_minimal or (self.video_layout and "videoLayout" not in options):
            self.media_keys.discard("video" if upgrade_minimal else "transport")
            self.sized_media.clear()
            if options.get("state"):
                # Upgrade the previous preset's opposing top and bottom docks.
                video = self.panels["video"]
                mixed = self.panels["mixed"]
                if not video.isFloating():
                    self.docks.addDockWidget(LEFT, video, Qt.Vertical)
                    if not mixed.isFloating():
                        self.docks.splitDockWidget(video, mixed, Qt.Vertical)
                transport = self.panels["transport"]
                if not transport.isFloating():
                    self.docks.addDockWidget(LEFT, transport, Qt.Vertical)
        self.crop.setChecked(options.get("crop") is True)
        self.percent.setChecked(options.get("percent") is not False)
        skip = options.get("skip", 1)
        self.jump.setCurrentIndex(skip if type(skip) is int and 0 <= skip <= 3 else 1)
        self.meter.setChecked(bool(record.get("timeline", name != "Minimal")) if isinstance(record, dict) else name != "Minimal")
        self.page.compact.setChecked(bool(record.get("compact")) if isinstance(record, dict) else name == "Minimal")
        self.page.hint.setVisible(name != "Video" and not self.page.compact.isChecked())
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

    @property
    def popup(self):
        # Keep each native tool window permanently owned by its own view.
        return self.movie.popup if self.movie else self.panel_popup

    def reset_previews(self):
        self.panel_popup.dismiss()
        if self.movie:
            self.movie.popup.dismiss()
            self.movie.caption.text.clear_emphasis()
        for panel in self.panels.values():
            if isinstance(panel.text, LookupBrowser):
                panel.text.clear_emphasis()

    def hover_changed(self, enabled):
        if not enabled:
            self.reset_previews()

    def shutdown(self):
        if self.movie:
            self.movie.leave(False)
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
                bind_lines(panel.text, page, getattr(page.display, "latest", 0) - len(finals) + 1, len(finals))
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
                    body = f"Select a multilingual model that supports {native.name} translation."
                if not body:
                    body = ("Waiting for a completed translation…" if key == "english" and source.finals
                            else page.live.view.placeholder or "Waiting for speech…")
                    body = f'<span style="color:{self.dim};font-size:15px">{escape(body)}</span>'
            elif key == "summary":
                body = self.recap.html() if hasattr(self, 'recap') else "Discussion summary"
            elif key == "dictionary":
                if self.definition:
                    panel.listen.bind(self.definition)
                    panel.checks.bind(self.definition.language, self.definition.key)
                    body = definition_html(self.definition, size, self.dim)
                else:
                    panel.listen.bind(None)
                    panel.save_word.bind(None, None)
                    panel.checks.hide()
                    body = "Hover over a source word for a preview. Click to keep its definition here."
            else:
                if page.freeze.isChecked() and source.finals:
                    continue
                history, _, last = source.visible()
                first = last - len(history) + 1
                panel.text.first_key = first
                panel.text.lines = [SourceLine(t, page.modules.get(n))
                                    for n, t in enumerate(history, first)]
                bind_lines(panel.text, page, first, len(history))
                body = "".join(f'<p style="white-space:pre-wrap">{escape(t)}</p>' for t in history) or "Completed captions appear here."
            panel.lookups = links
            panel.set_html(f'<div align="{ALIGN[align]}" style="color:{self.ink};font-size:{size}px">{body}</div>', rows)
        if self.movie:
            self.movie.draw()
        self.annotations.submit()
        self.follow_speech()

    def follow_speech(self):
        page = self.page
        media = page.media
        line = media.source.segment if media and media.source else page.playback.timeline
        running = (self.active and cfg.get(cfg.spokenHighlight) and page.timings
                   and not page.freeze.isChecked() and line is not None)
        if running and not self.word_clock.isActive():
            self.word_clock.start()
        elif not running:
            self.word_clock.stop()
        for key in ("original", "mixed"):
            browser = self.panels[key].text
            target = None
            if running and key in self.enabled:
                pos = line.caption_position - getattr(line, "output_latency", 0.)
                latest = getattr(page.display, "latest", 0)
                for row in reversed(range(len(browser.lines))):
                    number = latest - len(browser.lines) + row + 1
                    target = next(((row, a, b) for t, u, a, b in page.timings.get(number, ())
                                   if t <= pos < u), None)
                    if target:
                        break
            browser.mark_spoken(target)
            if self.movie and self.movie.key == key:
                self.movie.caption.text.mark_spoken((0, *target[1:]) if target and target[0] == len(browser.lines)-1 else None)

