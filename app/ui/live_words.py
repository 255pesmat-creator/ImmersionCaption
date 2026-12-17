"""Interactive completed lines for the original Live Captions page."""
from PySide6.QtCore import Qt, QTimer, QRect, QEvent
from PySide6.QtGui import QCursor, QFontInfo
from PySide6.QtWidgets import QWidget, QHBoxLayout, QToolTip
from qfluentwidgets import isDarkTheme

from ..config import cfg
from ..immersion.contracts import SourceLine
from ..immersion.languages import lookup_word, MODULES, resolve
from .annotations import AnnotationCache
from .async_utils import run_async
from .caption_view import _marked
from .exclusions import WordPopup
from .quick_toggles import QuickToggles
from .workspace import CaptionBrowser, definition_html


class LiveBrowser(CaptionBrowser):
    def center_text(self):
        bar = self.verticalScrollBar()
        follow = bar.value() == bar.maximum()
        top = max(0, self.height() - int(self.document().size().height()) - 2)
        if self.viewportMargins().top() != top:
            self.setViewportMargins(0, top, 0, 0)
        if follow:
            bar.setValue(bar.maximum())


class LiveWords(QWidget):
    def __init__(self, live, study):
        super().__init__(live.card)
        self.page = study
        self.owner = self
        self.live = live
        self.ticket = 0
        self.saved = None
        self.pending = False
        self.annotations = AnnotationCache(self)
        self.popup = WordPopup(self)
        self.text = LiveBrowser(self)
        self.text.setFrameShape(LiveBrowser.NoFrame)
        self.text.setStyleSheet("QTextBrowser { background: transparent; border: none; }")
        self.text.setAccessibleName("Live captions")
        self.text.selectionChanged.connect(self.resume)
        body = QHBoxLayout(self)
        body.setContentsMargins(18, 14, 14, 18)
        body.addWidget(self.text)
        live.card.layout().addWidget(self)
        self.hide()
        row = QHBoxLayout()
        index = live.layout().indexOf(live.card)
        live.layout().removeWidget(live.card)
        self.quick = QuickToggles(live)
        row.addWidget(self.quick)
        row.addWidget(live.card, 1)
        live.layout().insertLayout(index, row, 1)
        self.clock = QTimer(self)
        self.clock.setInterval(40)
        self.clock.timeout.connect(self.follow)
        live.installEventFilter(self)
        live.languageChanged.connect(self.profile_changed)
        live.captions.changed.connect(self.draw)
        for item in (cfg.annotations, cfg.exclusions, cfg.spokenHighlight):
            item.valueChanged.connect(self.draw)
        cfg.hoverPreview.valueChanged.connect(self.hover_changed)
        self.profile_changed()

    def profile_changed(self, *_):
        self.ticket += 1
        self.popup.dismiss()
        self.quick.set_profile(self.page.profile)
        self.draw()

    def hover_changed(self, enabled):
        if not enabled:
            self.ticket += 1
            self.text.clear_emphasis()
            self.popup.dismiss()

    def eventFilter(self, obj, event):
        if obj is self.live:
            if event.type() == QEvent.Show:
                self.draw()
            elif event.type() == QEvent.Hide:
                self.clock.stop()
                self.ticket += 1
                self.popup.dismiss()
        return super().eventFilter(obj, event)

    def resume(self):
        if self.pending and not self.text.textCursor().hasSelection():
            QTimer.singleShot(0, self.draw)

    def draw(self, *_):
        if not self.live.isVisible():
            return
        model = self.live.captions
        line = self.page.playback.timeline
        timed = bool(line and getattr(line, "synchronized", False) and self.page.timings)
        synced = bool(line and getattr(line, "synchronized", False))
        self.quick.highlight.setEnabled(synced)
        self.quick.setVisible(synced or not self.quick.dictionary.isHidden()
                              or any(not b.isHidden() for b in self.quick.readings.values()))
        self.quick.highlight.setToolTip(self.page.quick.highlight.toolTip() if self.quick.highlight.isEnabled()
                                      else "Spoken word timing requires synchronized playback. Live speech appears immediately.")
        usable = bool(model.finals and (MODULES or timed))
        self.live.view.setVisible(not usable)
        self.setVisible(usable)
        if not usable:
            self.ticket += 1
            self.popup.dismiss()
            self.clock.stop()
            self.saved = None
            self.text.lines = ()
            self.text.examples = []
            self.text.clear_emphasis()
            self.text.mark_spoken(None)
            self.text.clear()
            return
        b = self.text
        if b.textCursor().hasSelection():
            self.pending = True
            return
        self.pending = False
        lines, partial, latest = model.visible()
        lines = lines[-24:]
        self.first = latest - len(lines) + 1
        lines = [SourceLine(t, self.page.modules.get(self.first+i)) for i,t in enumerate(lines)]
        style = self.live.view
        self.annotations.begin()
        rows = [self.annotations.spans(t, "original") for t in lines]
        pixels = QFontInfo(style.font_).pixelSize()
        parts = []
        for t in lines + ([partial] if partial else []):
            color = style.final_color if len(parts) < len(lines) else style.partial_color
            value = _marked(t, model.highlighter, model.highlight_color)
            parts.append(f'<p style="font-size:{pixels}px;white-space:pre-wrap;margin:0 0 6px;color:{color.name()}">{value}</p>')
        key = (parts, rows, style.font_.toString(), latest)
        b.lines = lines
        from .saved import bind_lines
        bind_lines(b, self.page, self.first, len(lines))
        if self.saved != key:
            self.saved = key
            bar = b.verticalScrollBar()
            previous = bar.value()
            follow = previous == bar.maximum()
            waiting = b.hover_timer.isActive()
            b.clear_emphasis()
            b.mark_spoken(None)
            b.document().setDefaultFont(style.font_)
            b.setHtml("".join(parts))
            b.readings.apply(rows)
            b.center_text()
            bar.setValue(bar.maximum() if follow else previous)
            if waiting and b.pointer_here() and not self.popup.isVisible():
                b.emphasize_at(b.viewport().mapFromGlobal(QCursor.pos()))
        self.annotations.submit()
        if timed and cfg.get(cfg.spokenHighlight):
            self.clock.start()
        else:
            self.clock.stop()
        self.follow()

    def follow(self):
        line = self.page.playback.timeline
        target = None
        if not line:
            self.clock.stop()
        if line and self.clock.isActive():
            pos = line.caption_position - getattr(line, "output_latency", 0.)
            for i in reversed(range(len(self.text.lines))):
                target = next(((i, a, b) for t,u,a,b in self.page.timings.get(self.first+i, ())
                               if t <= pos < u), None)
                if target:
                    break
        self.text.mark_spoken(target)

    def lookup(self, target, hover=None):
        text, offset, pick = target
        module = resolve(getattr(text, "language", None) or self.page.profile, text)
        if not hasattr(module, "lookup"):
            return
        self.ticket += 1
        ticket = self.ticket
        point = hover or QCursor.pos()
        anchor = QRect(point.x()-9, point.y()-12, 18, 24)

        def done(entry):
            if ticket != self.ticket or not self.isVisible():
                return
            if hover is not None and (not cfg.get(cfg.hoverPreview) or not anchor.contains(QCursor.pos())):
                return
            if entry:
                dim = "#abb1c9" if isDarkTheme() else "#68718a"
                self.popup.present(self.text, entry, definition_html(entry, 14, dim, True), anchor, source=text)
            elif hover is None:
                QToolTip.showText(point, "No dictionary entry available.", self.text)

        run_async(lambda: lookup_word(module, text, offset, pick), done, self, lambda _: done(None))
