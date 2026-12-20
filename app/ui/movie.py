"""Temporary full-screen presentation sharing the current player and caption feeds."""
from html import escape

from PySide6.QtCore import Qt, QPoint, QTimer, QEvent
from PySide6.QtGui import QShortcut, QKeySequence, QColor, QPainter, QWindow, QFont
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QToolButton, QDialog,
                               QFontComboBox, QFormLayout, QSpinBox, QPushButton)

from ..config import cfg

from .workspace import CaptionBrowser, Panel, VideoControls
from .saved import bind_lines
from .exclusions import WordPopup


class Subtitles(QWidget):
    lookup = Panel.lookup

    def __init__(self, movie):
        super().__init__(movie, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.owner = movie.ws
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.text = CaptionBrowser(self)
        self.text.setStyleSheet("QTextBrowser {background:transparent; border:0; color:white;}")
        self.text.viewport().setAutoFillBackground(False)
        self.text.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.text.document().setDocumentMargin(0)
        self.signature = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(19, 20, 24, 192))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(self.rect(), 10, 10)
        painter.end()


class Movie(QWidget):
    linger_ms = 2000
    feeds = (("mixed", "Immersion"), ("original", "Original"), ("english", "English"), (None, "Off"))

    def __init__(self, ws):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.ws = ws
        self.media = ws.page.media
        self.setWindowTitle("ImmersionCaption · Movie mode")
        self.setWindowIcon(ws.window().windowIcon())
        self.setStyleSheet("Movie { background:black; }")
        self.frame = QVBoxLayout(self)
        self.frame.setContentsMargins(0, 0, 0, 0)
        self.popup = WordPopup(ws, self)
        self.caption = Subtitles(self)
        self.hide_at = None
        self.media.player.positionChanged.connect(self.check_silence)
        self.key = "mixed"
        self.added = set()
        self.buttons = []
        self.add("Captions: Immersion", self.cycle)
        self.editor = None
        self.pointer_hidden = False
        self.single_click = QTimer(self, singleShot=True)
        self.single_click.setTimerType(Qt.PreciseTimer)
        self.single_click.timeout.connect(self.toggle_playback)
        self.add("⚙", self.settings)
        self.buttons[-1].setToolTip("Caption font and size")
        self.buttons[-1].setAccessibleName("Caption settings")
        self.add("Controls", self.controls)
        self.add("Exit (Esc)", self.leave)
        self.escape = QShortcut(QKeySequence("Esc"), self)
        self.escape.activated.connect(self.leave)

    def add(self, label, callback):
        button = QToolButton(self.media.transport)
        button.setText(label)
        button.setAutoRaise(True)
        button.setFocusPolicy(Qt.NoFocus)
        button.clicked.connect(lambda: callback())
        self.media.transport.controls.addWidget(button)
        self.buttons.append(button)

    def enter(self):
        ws = self.ws
        ws.reset_previews()
        ws.request += 1
        ws.hover_controls.configure(self.media, ws.panels["transport"], False)
        self.bar = VideoControls(ws.panels["video"], self)
        self.frame.addWidget(self.media.video)
        self.media.video.show()
        self.setScreen(ws.window().screen())
        self.setFocusPolicy(Qt.StrongFocus)
        self.showFullScreen()
        # Qt Multimedia embeds a native video window inside the widget.
        self.surfaces = [self.media.video, *self.media.video.findChildren(QWidget)]
        self.surfaces.extend(w for w in self.windowHandle().findChildren(QWindow) if w.parent() and not w.isTopLevel())
        for surface in self.surfaces:
            surface.installEventFilter(self)
        self.activateWindow()
        self.setFocus()
        ws.page.layout_button.setText("Layout · Movie mode")
        self.select(0)

    def owns_shortcut_target(self, target):
        """Qt can deliver a fullscreen key to the native video or either tool window."""
        if not self.isVisible() or self.isMinimized() or self.editing():
            return False
        windows = (self, self.caption, self.bar)
        if isinstance(target, QWindow):
            return target in self.surfaces or any(target is w.windowHandle() for w in windows)
        return isinstance(target, QWidget) and target.window() in windows

    def editing(self):
        return self.editor is not None and self.editor.isVisible()

    def hide_pointer(self, hidden):
        if hidden == self.pointer_hidden:
            return
        self.pointer_hidden = hidden
        for surface in self.surfaces:
            if hidden:
                surface.setCursor(Qt.BlankCursor)
            else:
                surface.unsetCursor()

    def toggle_playback(self):
        if self.ws.movie is self and not self.editing() and not self.popup.isVisible():
            self.ws.window().playback_keys.invoke("play")

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) and event.button() == Qt.LeftButton:
            self.bar.last = None
            self.hide_pointer(False)
            if event.type() == QEvent.MouseButtonDblClick:
                self.single_click.stop()
                self.leave()
            elif not self.popup.isVisible() and not self.editing():
                # Wait for the system double-click interval before changing playback.
                self.single_click.start(QApplication.doubleClickInterval())
            return True
        return super().eventFilter(obj, event)

    def resize_captions(self, delta):
        size = max(50, min(200, cfg.get(cfg.movieSize) + delta))
        cfg.set(cfg.movieSize, size)
        self.redraw()

    def settings(self):
        if self.editing():
            return
        dialog = self.editor = QDialog(self, Qt.Tool)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.setWindowTitle("Movie captions")
        form = QFormLayout(dialog)
        font = QFontComboBox(dialog)
        font.setEditable(False)
        default = self.caption.text.font()
        font.setCurrentFont(QFont(cfg.get(cfg.movieFont)) if cfg.get(cfg.movieFont) else default)
        size = QSpinBox(dialog)
        size.setRange(50, 200)
        size.setSingleStep(10)
        size.setSuffix("%")
        size.setValue(cfg.get(cfg.movieSize))
        form.addRow("Font", font)
        form.addRow("Size", size)
        reset = QPushButton("Restore defaults", dialog)
        done = QPushButton("Done", dialog)
        form.addRow(reset, done)

        def change_font(value):
            cfg.set(cfg.movieFont, value.family())
            self.redraw()

        def restore():
            font.setCurrentFont(default)
            cfg.set(cfg.movieFont, "")
            size.setValue(100)
            self.redraw()

        font.currentFontChanged.connect(change_font)
        size.valueChanged.connect(lambda value: self.resize_captions(value - cfg.get(cfg.movieSize)))
        reset.clicked.connect(restore)
        done.clicked.connect(dialog.accept)
        dialog.finished.connect(lambda _: setattr(self, "editor", None))
        dialog.adjustSize()
        dialog.move(self.mapToGlobal(QPoint(max(0, self.width()-dialog.width()-36), 60)))
        dialog.show()
        dialog.activateWindow()

    def controls(self):
        main = self.ws.window()
        if main.isMinimized():
            main.showNormal()
        main.raise_()
        main.activateWindow()

    def cycle(self):
        self.select((self.index + 1) % len(self.feeds))

    def select(self, index):
        self.index = index
        self.key, label = self.feeds[index]
        self.buttons[0].setText("Captions: " + label)
        self.ws.popup.dismiss()
        self.ws.request += 1
        if self.key is None:
            self.draw()
            return
        check = getattr(self.ws.page, self.key)
        if not check.isChecked():
            self.added.add(self.key)
            self.ws.toggle(self.key, True)
        self.ws.page.refresh()
        self.ws.draw()

    def leave(self, refresh=True):
        ws = self.ws
        if ws.movie is not self:
            return
        self.single_click.stop()
        self.media.player.positionChanged.disconnect(self.check_silence)
        self.hide_pointer(False)
        for surface in self.surfaces:
            surface.removeEventFilter(self)
        if self.editing():
            self.editor.close()
        ws.reset_previews()
        ws.movie = None
        ws.request += 1
        self.caption.hide()
        self.bar.configure(self.media, ws.panels["transport"], False)
        if hasattr(ws, "recap"):
            ws.recap.release_movie(self)
        for button in self.buttons:
            self.media.transport.controls.removeWidget(button)
            button.hide()
            button.deleteLater()
        ws.panels["video"].body.addWidget(self.media.video)
        self.media.video.show()
        self.hide()
        if any(getattr(ws.page, k).isChecked() for k, _ in self.feeds if k and k not in self.added):
            for key in self.added:
                getattr(ws.page, key).setChecked(False)
        ws.refresh_picker()
        if refresh:
            ws.reconcile()
            self.controls()
        self.deleteLater()

    def closeEvent(self, event):
        self.leave()
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self.redraw)

    def redraw(self):
        if self.ws.movie is self:
            self.ws.draw()

    def check_silence(self, position):
        if (self.hide_at is not None and position >= self.hide_at
                and not self.ws.page.freeze.isChecked()):
            self.caption.hide()

    def draw(self):
        page = self.ws.page
        strip = self.caption
        if self.key is None:
            self.hide_at = None
            strip.hide()
            return
        browser = strip.text
        finals, partial = getattr(page.display, self.key).last_lines(1)
        line = partial or (finals[-1] if finals else "")
        translation = (page.translations.get(page.display.latest)
                       if page.reveal and self.key != "english" and finals and not partial else None)
        if translation:
            line = translation
        # Use media time so pausing and buffering preserve the current subtitle.
        self.hide_at = None
        if line and not partial:
            key = page.display.latest
            words = page.timings.get(key)
            span = page.live.captions.spans.get(key)
            if words or span:
                end = words[-1][1] if words else span[1]
                self.hide_at = round(end * 1000) + self.linger_ms
                if self.media.player.position() >= self.hide_at and not page.freeze.isChecked():
                    strip.hide()
                    return
        if not line and self.key == "english" and not page.supported:
            line = "Select a model with English translation support."
        if not line:
            strip.hide()
            strip.signature = None
            return
        browser.lines = [line] if self.key != "english" and not translation else []
        bind_lines(browser, page, getattr(page.display, "latest", 0), int(bool(finals)))
        spans = self.ws.annotations.spans(line, self.key) if browser.lines else ()
        width = int(self.width() * .86)
        size = max(21, min(54, round(self.height() / 27)))
        size = round(size * cfg.get(cfg.movieSize) / 100)
        family = cfg.get(cfg.movieFont)
        signature = self.key, line, spans, width, size, family, bool(translation)
        if signature != strip.signature:
            strip.signature = signature
            browser.clear_emphasis()
            browser.mark_spoken(None)
            browser.resize(width-40, 80)
            browser.document().setDefaultFont(QFont(family) if family else browser.font())
            browser.setHtml(f'<p align="center" style="margin:0;color:white;font-size:{size}px;">{escape(line)}</p>')
            browser.readings.apply([spans])
            doc = browser.document()
            doc.setTextWidth(width-40)
            width = min(width, int(doc.idealWidth()) + 46)
            doc.setTextWidth(width-40)
            height = min(int(self.height()*.42), int(doc.size().height()) + 24)
            strip.resize(width, height)
            browser.setGeometry(20, 8, width-40, height-16)
            browser.center_text()
        strip.move(self.mapToGlobal(QPoint((self.width()-strip.width())//2,
                                           self.height()-strip.height()-max(82, self.height()//12))))
        if not strip.isVisible() and self.isVisible() and not self.isMinimized():
            strip.show()
