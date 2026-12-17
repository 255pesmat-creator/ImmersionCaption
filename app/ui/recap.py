"""Manual discussion panel and temporary recap. Both use one opt-in engine."""
from html import escape

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QLabel, QApplication

from ..config import cfg
from .playback import timestamp
from .shortcuts import bindings


class Recap(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.service = service = window.summary_service
        self.workspace = ws = window.immersion.workspace
        ws.recap = self
        self.panel = ws.panels['summary']
        self.settings = window.settings_page.summary_panel
        self.rails = (window.immersion.quick, window.live.words.quick)
        self.available = False
        self.temporary = False
        self.waiting = False
        self.show_source = False
        self.records = ()
        self.text = self.label = ''
        self.popup = None
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.dismiss)
        for rail in self.rails:
            rail.summary.clicked.connect(self.toggle)
        self.settings.availability.connect(self.sync)
        cfg.summaryEnabled.valueChanged.connect(self.enabled)
        service.progress.connect(self.progress)
        service.ready.connect(self.ready)
        service.invalidated.connect(self.clear)
        service.failed.connect(self.failed)
        cfg.shortcuts.valueChanged.connect(lambda _: ws.draw())
        self.sync(self.settings.enabled.isEnabled())

    def sync(self, available):
        self.available = available
        for rail in self.rails:
            rail.summary_state(available)
        self.panel.recap_refresh.setEnabled(available and cfg.get(cfg.summaryEnabled))
        self.workspace.draw()

    def toggle(self, on):
        self.settings.toggle(on)
        if on and self.window.immersion.active:
            self.workspace.toggle('summary', True)
            self.panel.raise_()

    def enabled(self, on):
        if not on:
            self.clear()
            if 'summary' in self.workspace.enabled:
                self.workspace.toggle('summary', False)
        self.sync(self.available)

    def dismiss(self):
        self.timeout.stop()
        if self.popup:
            self.popup.hide()
            self.popup.clear()

    def clear(self):
        self.dismiss()
        self.records = ()
        self.text = self.label = ''
        self.show_source = self.temporary = self.waiting = False
        self.panel.recap_source.setEnabled(False)
        self.panel.text.clear()
        self.panel.last_html = None
        self.workspace.draw()

    def request(self, temporary=False):
        if not self.available or not cfg.get(cfg.summaryEnabled):
            return
        self.clear()
        self.waiting = True
        self.temporary = temporary
        self.progress("Preparing recap…")
        if not self.service.request() and self.waiting:
            self.failed("Check the local engine in Settings → Summary.")

    def progress(self, message):
        if not self.waiting:
            return
        self.text = message
        if self.temporary:
            self.show("Quick recap", message)
        self.workspace.draw()

    def failed(self, message):
        if not self.waiting or not cfg.get(cfg.summaryEnabled):
            return
        self.waiting = False
        self.text = message
        self.label = ''
        if self.temporary:
            self.show("Quick recap", message)
        self.temporary = False
        self.workspace.draw()

    def ready(self, kind, text, records):
        if kind == 'sample' or not cfg.get(cfg.summaryEnabled):
            return
        self.waiting = False
        self.records = records
        self.label = {"previous": "Earlier recap", "brief": "Brief recap"}.get(kind, "AI recap")
        self.text = text
        self.panel.recap_source.setEnabled(bool(records))
        if self.temporary:
            self.show(self.label, text)
        self.temporary = False
        self.workspace.draw()

    def sources(self):
        self.show_source = not self.show_source
        self.workspace.draw()

    def html(self):
        if not self.available:
            return "Install the local engine in Settings → Summary → Download engine."
        if not cfg.get(cfg.summaryEnabled):
            return "Enable Discussion summary on the left to request a recap."
        if not self.text:
            key = bindings()['recap']
            hint = f" Press {escape(key)} for a temporary recap." if key else ""
            return "Select ↻ to summarize completed captions." + hint
        result = escape(self.text).replace('\n', '<br>')
        if self.records:
            start, end = timestamp(self.records[0][1]), timestamp(self.records[-1][2])
            result = (f'<b style="color:{self.workspace.accent}">{self.label}</b>'
                      f' · {start} – {end}<p>{result}</p>')
            if self.show_source:
                result += '<hr>' + '<br>'.join(f'{timestamp(a)} · {escape(line)}'
                                               for _, a, _, line in self.records)
        return result

    def release_movie(self, movie):
        if self.popup and self.popup.parentWidget() is movie:
            self.dismiss()
            self.popup.deleteLater()
            self.popup = None

    def show(self, title, text):
        movie = self.workspace.movie
        owner = movie or self.window
        if self.popup and self.popup.parentWidget() is not owner:
            self.dismiss()
            self.popup.deleteLater()
            self.popup = None
        if not self.popup:
            flags = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
            self.popup = QLabel(owner, flags if not movie else flags & ~Qt.WindowStaysOnTopHint)
            self.popup.setAttribute(Qt.WA_ShowWithoutActivating)
            self.popup.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.popup.setWordWrap(True)
            self.popup.setTextFormat(Qt.RichText)
            self.popup.setStyleSheet("background:#192e40;color:white;padding:16px;font-size:16px;border-radius:10px")
        anchor = movie or QApplication.activeWindow() or self.window
        area = anchor.frameGeometry()
        screen = anchor.screen().availableGeometry()
        self.popup.setFixedWidth(min(460, max(240, area.width()-40)))
        self.popup.setMaximumHeight(max(140, min(area.height(), screen.height())//2))
        self.popup.setText(f'<b style="color:#85e5dd">{escape(title)}</b><br>{escape(text)}')
        self.popup.adjustSize()
        x = area.center().x() - self.popup.width()//2
        y = area.top() + 40 if movie else area.bottom() - self.popup.height() - 80
        self.popup.move(max(screen.left(), min(x, screen.right()-self.popup.width())),
                        max(screen.top(), min(y, screen.bottom()-self.popup.height())))
        self.popup.show()
        if not self.waiting:
            self.timeout.start(10000)

