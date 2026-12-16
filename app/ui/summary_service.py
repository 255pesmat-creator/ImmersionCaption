"""GUI owner for one cancellable summary job and a short-lived CPU worker."""
from threading import Event
from time import monotonic

from PySide6.QtCore import QObject, QTimer, Signal

from ..config import cfg, native
from ..summary import component
from ..summary.context import snapshot, unanswered, should_defer, still_heard, result_kind
from .async_utils import run_async


class SummaryService(QObject):
    changed = Signal()
    ready = Signal(str, str, object)  # kind, text, original timed source
    invalidated = Signal()
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.engine = None
        self.job = None
        self.pending = None
        self.last = None
        self.slow_until = 0.
        self.first = window.captions.final_count + 1
        self.buffered = False
        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.update_idle()
        cfg.summaryIdle.valueChanged.connect(self.update_idle)
        cfg.summaryPriority.valueChanged.connect(self.retry)
        self.idle.timeout.connect(self.unload)
        self.watch = QTimer(self)
        self.watch.setInterval(200)
        self.watch.timeout.connect(self.check)
        self.listening = False
        cfg.summaryEnabled.valueChanged.connect(self.set_enabled)
        if not component.installed():
            cfg.set(cfg.summaryEnabled, False)
        self.set_enabled(cfg.get(cfg.summaryEnabled))

    def update_idle(self, *_):
        self.idle.setInterval(cfg.get(cfg.summaryIdle) * 60000)

    def retry(self, *_):
        if self.pending:
            self.check()

    def set_enabled(self, enabled):
        if self.listening == enabled:
            return
        self.listening = enabled
        window = self.window
        if not enabled:
            window.controller.latency.disconnect(self.latency)
            window.controller.captionPressure.disconnect(self.yield_to_speech)
            window.controller.timelineChanged.disconnect(self.timeline_changed)
            window.captions.cleared.disconnect(self.reset)
            self.disable()
            return
        # Reuse the caption model, including already heard lines from this session.
        self.first = 0
        self.buffered = self.clock() is not None
        self.slow_until = 0.
        window.controller.latency.connect(self.latency)
        window.controller.captionPressure.connect(self.yield_to_speech)
        window.controller.timelineChanged.connect(self.timeline_changed)
        window.captions.cleared.connect(self.reset)

    def timeline_changed(self, line):
        self.reset()
        self.buffered = line is not None

    def reset(self):
        self.first = self.window.captions.final_count + 1
        self.slow_until = 0.
        interrupted = self.pending or (self.job and self.job[1] is not None)
        self.pending = None
        self.invalidate()
        if interrupted:
            if self.job and self.job[1] is not None:
                self.unload()
            self.failed.emit("Playback changed. Request a recap at the new position.")
            self.changed.emit()

    def invalidate(self):
        if self.last is not None:
            self.last = None
            self.invalidated.emit()
        if not self.job and not self.pending:
            self.watch.stop()

    def latency(self, seconds):
        if seconds > 1.5:
            self.yield_to_speech()

    def yield_to_speech(self):
        if cfg.get(cfg.summaryEnabled):
            self.slow_until = monotonic() + 5


    @property
    def loaded(self):
        return bool(self.engine and self.engine.loaded)

    def clock(self):
        study = self.window.immersion
        if study.media and study.media.source:
            return study.media.source.segment
        return study.playback.timeline

    def capture(self):
        clock = self.clock()
        if clock is None and (self.buffered or self.window.immersion.file_selected):
            return None
        return snapshot(self.window.captions, clock, self.first)

    def busy(self):
        return should_defer(cfg.get(cfg.summaryPriority), self.clock(), monotonic() < self.slow_until)

    def current(self, request):
        return still_heard(request, self.window.captions, self.clock())

    def check(self):
        if self.last and not self.current(self.last):
            self.invalidate()
        if self.job:
            cancel, request = self.job
            if request and not cancel.is_set() and not self.current(request):
                self.unload()
                if not self.pending:
                    self.failed.emit("Playback changed. Request a recap at the new position.")
            return
        if self.pending:
            request = self.pending
            if not self.current(request):
                self.pending = None
                self.watch.stop()
                self.failed.emit("Playback changed. Request a recap at the new position.")
                self.changed.emit()
            elif unanswered(request.text) or not self.busy():
                self.pending = None
                self.start(request, request.text)

    def unload(self):
        self.idle.stop()
        if self.job:
            self.job[0].set()
        if self.engine:
            self.engine.stop()
        self.changed.emit()

    def disable(self):
        if self.job or self.pending:
            self.invalidated.emit()
        self.pending = None
        self.watch.stop()
        self.invalidate()
        self.unload()
        self.engine = None

    def request(self, *, sample=False):
        if not cfg.get(cfg.summaryEnabled) or not component.installed():
            return False
        if sample:
            if self.job or self.pending or self.busy():
                self.failed.emit("Wait for the current task to finish before testing.")
                return False
            self.start(None, "The café is closed today. Let's meet at the library instead. See you at the library.")
            return True
        request = self.capture()
        if not request or not request.captions:
            self.failed.emit("Waiting for completed speech.")
            return False
        self.last = None
        self.watch.start()
        if self.job and not self.job[0].is_set() and self.job[1] == request:
            self.pending = None
            self.progress.emit("Summarizing completed captions…")
            return True
        if self.job or (not unanswered(request.text) and self.busy()):
            self.pending = request
            self.progress.emit("Queued · Latest request will run next." if self.job else
                               "Queued · Waiting for playback to catch up…")
            self.changed.emit()
            return True
        self.pending = None
        self.start(request, request.text)
        return True

    def start(self, request, text):
        sample = request is None
        if not sample and unanswered(text):
            self.last = request
            self.watch.start()
            self.ready.emit('excerpt', text, request.captions)
            self.changed.emit()
            return
        if not sample:
            self.progress.emit("Summarizing completed captions…")
        if self.engine is None:
            from ..summary.engine import Engine
            self.engine = Engine()
        cancel = Event()
        self.job = (cancel, request)
        self.idle.stop()
        self.watch.start()
        self.changed.emit()

        def done(result):
            self.job = None
            if self.pending and cfg.get(cfg.summaryEnabled):
                if self.loaded:
                    self.idle.start()
                if sample and result is not None and not cancel.is_set():
                    self.ready.emit('sample', result[0], ())
                if self.busy():
                    self.progress.emit("Queued · Waiting for playback to catch up…")
                self.check()
                self.changed.emit()
                return
            if not cancel.is_set() and cfg.get(cfg.summaryEnabled):
                if self.loaded:
                    self.idle.start()
                if result is None:
                    self.failed.emit("Local generation failed. Check the installation and available memory.")
                elif sample:
                    self.ready.emit('sample', result[0], ())
                elif self.current(request):
                    kind = result_kind(text, *result)
                    self.last = request
                    self.ready.emit(kind, result[0] if kind == 'summary' else text, request.captions)
                else:
                    self.failed.emit("Playback changed. Request a recap at the new position.")
            if not self.last:
                self.watch.stop()
            self.changed.emit()

        engine = self.engine

        def generate():
            try:
                return engine.generate(text, native, cancel)
            except Exception:
                # Stopping the worker can interrupt startup or an active HTTP read.
                if not cancel.is_set():
                    raise
                return None

        run_async(generate, done, self, lambda _: done(None))
        return True

