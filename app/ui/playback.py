"""Playback controls and a read-only view of previously presented captions."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QWidget, QToolButton, QMenu, QVBoxLayout
from qfluentwidgets import BodyLabel, CaptionLabel, ProgressBar


def timestamp(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes:02d}:{seconds:02d}"


class PlaybackStrip(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.timeline = None
        self.enabled_for_layout = True
        self.page = parent
        self.source = parent.live.captions
        self.review_timer = QTimer(self)
        self.review_timer.setInterval(50)
        self.review_timer.timeout.connect(self.follow)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        row = QHBoxLayout()
        layout.addLayout(row)
        row.setContentsMargins(4, 2, 4, 2)
        row.setSpacing(12)
        def button(text, hint, slot):
            control = QToolButton(self)
            control.setText(text)
            control.setToolTip(hint)
            control.setAccessibleName(hint)
            control.setAutoRaise(True)
            control.setMinimumHeight(28)
            control.clicked.connect(slot)
            row.addWidget(control)
            return control

        self.back = button("−10 s", "Rewind ten seconds", lambda: self.command("jump", -10))
        self.pause = button("Pause", "Pause playback while capture continues", lambda: self.command("pause"))
        self.forward = button("+10 s", "Skip forward ten seconds", lambda: self.command("jump", 10))
        self.replay = button("Replay ▾", "Replay a completed sentence", self.sentences)
        self.normal = button("Catch up", "Resume at the normal buffered delay", lambda: self.command("normal"))
        self.warning = CaptionLabel(self)
        self.warning.setWordWrap(True)
        layout.addWidget(self.warning)
        self.warning.hide()
        self.status = BodyLabel(self)
        self.bar = ProgressBar(self)
        self.bar.setAccessibleName("Buffer fill")
        self.bar.setRange(0, 1000)
        self.bar.setMinimumWidth(32)
        self.delay = BodyLabel(self)
        self.target = CaptionLabel(self)
        row.addWidget(self.status)
        row.addWidget(self.bar, 1)
        row.addWidget(self.delay)
        row.addWidget(self.target)
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.refresh)
        self.hide()

    def bind(self, timeline):
        self.review_timer.stop()
        self.timeline = timeline
        self.source.review(None)
        self.first_key = self.source.final_count + 1
        self.setVisible(timeline is not None and self.enabled_for_layout)
        if self.isVisible():
            self.refresh()

    def set_enabled(self, enabled):
        self.enabled_for_layout = enabled
        self.setVisible(self.timeline is not None and enabled)

    def command(self, action, seconds=0):
        if self.timeline is None:
            return
        self.page.freeze.setChecked(False)
        self.timeline.control(action, seconds)
        self.review_timer.start()

    def follow(self):
        line = self.timeline
        if line is None or line.commands:
            return
        if line.paused:
            self.review_timer.stop()
        if line.playhead >= line.edge:
            self.source.review(None)
            self.review_timer.stop()
            return
        # Keep the original keys, translations and word selections. Never re-emit
        # finals or write replayed text to session history.
        key = self.source.final_count
        for n, (start, end) in reversed(self.source.spans.items()):
            if n < self.first_key or line.caption_deadline(start, end, line.lead_ms) <= line.caption_position:
                break
            key = n - 1
        self.source.review(key if key < self.source.final_count or self.source.partial else None)

    def available(self):
        line = self.timeline
        if line is None:
            return
        earliest = line.oldest * line.period
        for key, (start, _) in reversed(self.source.spans.items()):
            if key >= self.first_key and earliest <= start <= line.edge * line.period:
                yield key, start

    def sentences(self):
        line = self.timeline
        menu = QMenu(self)
        for key, start in self.available():
            text = self.source.finals[key - self.source.final_count - 1]
            label = text[:52].replace("&", "&&")
            action = menu.addAction(f"{timestamp(start)}   {label}")
            action.setData(start)
        selected = menu.exec(self.replay.mapToGlobal(self.replay.rect().bottomLeft()))
        if selected and self.timeline is line and line:
            if selected.data() >= line.oldest * line.period:
                self.command("sentence", selected.data())
            else:
                from PySide6.QtWidgets import QToolTip
                QToolTip.showText(self.replay.mapToGlobal(self.replay.rect().center()), "This recording expired.")
        menu.deleteLater()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def refresh(self):
        if self.timeline is None:
            return
        line = self.timeline
        pos = line.snapshot()
        self.pause.setText("Resume" if line.paused else "Pause")
        hint = "Resume from the retained audio" if line.paused else "Pause playback while capture continues"
        self.pause.setToolTip(hint)
        self.pause.setAccessibleName(hint)
        self.pause.setEnabled(line.started)
        self.back.setEnabled(line.playhead > line.oldest)
        self.forward.setEnabled(line.playhead < line.edge)
        self.normal.setEnabled(line.paused or line.playhead < line.edge)
        self.replay.setEnabled(next(self.available(), None) is not None)
        remaining = max(0., line.history_seconds - (line.edge - line.playhead) * line.period)
        if line.paused:
            notice = ("Pause point expired. Resume starts at the oldest retained audio." if line.expired else
                      f"Capture continues. Pause point expires in {timestamp(remaining)}.")
        elif remaining < 10:
            notice = "Near the history limit. Catch up to return to the normal delay."
        else:
            notice = ""
        self.warning.setText(notice)
        self.warning.setVisible(bool(notice))
        label = {"paused": "Paused", "buffering": "Buffering", "syncing": "Waiting for captions",
                 "refilling": "Waiting for audio", "playing": "Playing"}[pos.state]
        if line.started and not line.paused and line.playhead < line.edge:
            label = "Replay"
        self.status.setText(f"{label}  {timestamp(pos.played)}" if self.width() >= 710 else timestamp(pos.played))
        # After startup the bar tracks the playhead within the retained audio.
        if line.started:
            span = max(1, line.edge - line.oldest)
            self.bar.setValue(round(1000 * max(0, line.playhead - line.oldest) / span))
            self.bar.setAccessibleName("Position in replay history")
        else:
            self.bar.setValue(round(pos.fill * 1000))
            self.bar.setAccessibleName("Buffer fill")
        self.delay.setText(f"{pos.delay:.1f} s " + ("buffered" if pos.state == "buffering" else "behind"))
        self.target.setText(f"Target  {pos.target:g} s")
        self.target.setVisible(self.width() >= 810)
        self.setToolTip(f"Replay history {timestamp(line.oldest * line.period)} – {timestamp(line.edge * line.period)}\n"
                        f"Captured {timestamp(pos.captured)}  •  Played {timestamp(pos.played)}\n"
                        f"Audio buffer {pos.delay:.2f} s  •  Target {pos.target:g} s\n"
                        f"Device output latency estimate {pos.output_latency * 1000:.0f} ms, excluded from buffer delay.")
