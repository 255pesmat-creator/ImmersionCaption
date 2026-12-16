"""Session-relative media time. No Qt, device handles, audio copies or timers."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PlaybackPosition:
    captured: float
    played: float
    target: float
    state: str
    output_latency: float

    @property
    def delay(self):
        """Audio time between capture and the packet submitted for playback."""
        return max(0., self.captured - self.played)

    @property
    def fill(self):
        return min(1., self.delay / self.target) if self.target else 1.


class PlaybackTimeline:
    """One clock per capture. Only the audio callbacks advance the packet cursors."""
    def __init__(self, period, delay_ms, synchronized):
        self.period = period
        self.target = delay_ms / 1000
        self.depth = round(self.target / period)
        self.synchronized = synchronized
        self.written = self.playhead = 0
        self.paused = False
        self.started = False
        self.waiting = False
        self.starved = False
        self.output_latency = 0.

    def caption_deadline(self, start, end, lead_ms):
        anchor = start if self.synchronized else end
        return anchor + self.output_latency - lead_ms / 1000

    @property
    def caption_position(self):
        # Negative time lets a first caption lead the start of synchronized audio.
        if self.synchronized and not self.started:
            return min(0, self.written - self.depth) * self.period
        return self.playhead * self.period

    def snapshot(self):
        # Sample only on demand. The output cursor can never exceed the input.
        played = self.playhead
        captured = max(played, self.written)
        if self.paused:
            state = "paused"
        elif self.starved:
            state = "refilling"
        elif self.waiting:
            state = "syncing"
        elif not self.started:
            state = "buffering"
        else:
            state = "playing"
        return PlaybackPosition(captured * self.period, played * self.period,
                                self.target, state, self.output_latency)
