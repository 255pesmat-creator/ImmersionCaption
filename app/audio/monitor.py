"""VB-CABLE monitor. Never open a default input or fall back to another device."""
from collections import deque
from dataclasses import dataclass
import logging
import time

import numpy as np
import pyaudiowpatch as pa

from ..core.timeline import PlaybackTimeline
from .devices import _pa_lock, portaudio
from .mixer import TimedQueue
from .output_lease import OutputLease
from .resample import StreamResampler, rms_dbfs

RATE = 48000
FRAMES = 960
PERIOD = FRAMES / RATE
SILENCE = bytes(FRAMES * 8)
INPUT = "CABLE Output (VB-Audio Virtual Cable)"
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Route:
    output: str
    delay_ms: int = 2000
    lead_ms: int = 300
    auto_route: bool = False
    synchronized: bool = False
    sync_seconds: int = 9
    history_seconds: int = 120

    def __post_init__(self):
        if self.history_seconds not in (30, 60, 120):
            raise ValueError("Invalid replay duration")
        if self.synchronized:
            if self.sync_seconds not in (9, 10, 11, 12):
                raise ValueError("Invalid synchronized delay")
            object.__setattr__(self, "delay_ms", self.sync_seconds * 1000)
        if not 0 <= self.delay_ms <= (12000 if self.synchronized else 5000) or not 0 <= self.lead_ms <= 1000:
            raise ValueError("Invalid buffer timing")
        if not self.output or "cable" in self.output.lower() or "vb-audio" in self.output.lower():
            raise ValueError("Choose a separate headphone or speaker output.")


def endpoints(api):
    host = api.get_host_api_info_by_type(pa.paWASAPI)
    devices = [d for d in api.get_device_info_generator() if d["hostApi"] == host["index"]
               and not d.get("isLoopbackDevice") and int(d["defaultSampleRate"]) == RATE]
    sources = [d for d in devices if d["name"] == INPUT and d["maxInputChannels"] == 2]
    outputs = [d for d in devices if d["maxOutputChannels"] == 2
               and "cable" not in d["name"].lower() and "vb-audio" not in d["name"].lower()]
    outputs.sort(key=lambda d: d["index"] != host["defaultOutputDevice"])
    return sources, outputs


def available_outputs():
    with portaudio() as api:
        inputs, outputs = endpoints(api)
        if len(inputs) != 1:
            raise ValueError("VB-CABLE Output is unavailable. Check the driver and 48 kHz stereo format.")
        return [d["name"] for d in outputs]


class DelayLine(PlaybackTimeline):
    """Capture queue feeds a bounded replay ring owned by the output callback."""
    def __init__(self, delay_ms, synchronized=False, history_seconds=120, lead_ms=300):
        super().__init__(PERIOD, delay_ms, synchronized)
        self.lead_ms = lead_ms
        self.history_seconds = history_seconds
        self.history = [None] * (round(history_seconds / PERIOD) + 1)
        self.edge = 0
        self.commands = deque()
        self.expired = False
        self.ready_until = 0.0
        self.hold_budget = round(2 / PERIOD) if synchronized else 0
        self.queue = deque(maxlen=self.depth + self.hold_budget + 12)
        self.underruns = 0
        self.skipped = 0

    def push(self, packet):
        self.written += 1
        self.queue.append((self.written, packet))

    @property
    def oldest(self):
        return max(0, self.edge - round(self.history_seconds / PERIOD))

    def control(self, action, seconds=0):
        # UI never mutates the ring or the playback cursor.
        self.commands.append((action, seconds))

    def _controls(self):
        while self.commands:
            action, seconds = self.commands.popleft()
            if action == "pause":
                self.paused = not self.paused
            elif action == "normal":
                self.paused = False
                self.playhead = self.edge
            elif action == "jump":
                self.playhead += round(seconds / PERIOD)
            elif action == "sentence":
                self.paused = False
                self.playhead = int(seconds / PERIOD)
            self.playhead = min(self.edge, max(self.oldest, self.playhead))
            self.expired = False

    def pull(self):
        if self.commands:
            self._controls()
        following = self.playhead == self.edge
        self._advance()
        if self.paused:
            self.expired = self.playhead < self.oldest
            return SILENCE
        if self.playhead >= self.edge:
            return SILENCE
        self.playhead = self.edge if following else max(self.oldest, self.playhead) + 1
        item = self.history[self.playhead % len(self.history)]
        if item is None or item[0] != self.playhead:
            # Endpoint drift correction may have skipped this capture packet.
            self.playhead = self.edge
            item = self.history[self.edge % len(self.history)]
        return item[1]

    def _advance(self):
        if not self.started and len(self.queue) <= self.depth:
            return
        if not self.queue:
            self.starved = True
            self.underruns += 1
            return
        self.starved = False
        # Keep every packet during a bounded wait. Never block the audio callback.
        if self.hold_budget and self.queue[0][0] * PERIOD > self.ready_until:
            self.waiting = True
            self.hold_budget -= 1
            self.depth += 1
            return
        self.waiting = False
        self.started = True
        # Keep independent endpoint clocks bounded if the capture clock runs fast.
        while len(self.queue) > self.depth + 5:
            skipped = self.queue.popleft()
            self.history[skipped[0] % len(self.history)] = skipped
            self.skipped += 1
        # Retain the same immutable packet references, with no additional audio copy.
        item = self.queue.popleft()
        self.edge = item[0]
        self.history[self.edge % len(self.history)] = item


class BufferedCapture:
    def __init__(self, route):
        self.route = route
        self.api = self.reader = self.writer = None
        self.lease = None
        self.running = False

    def start(self, selection=None):
        self.stop()
        self.line = DelayLine(self.route.delay_ms, self.route.synchronized,
                              self.route.history_seconds, self.route.lead_ms)
        self.output = TimedQueue()
        self.resampler = StreamResampler(RATE)
        self.level = -120.
        self.failure = ""
        self.last_in = self.last_out = time.monotonic()
        try:
            with _pa_lock:
                self.api = pa.PyAudio()
                inputs, outputs = endpoints(self.api)
                selected = [d for d in outputs if d["name"] == self.route.output]
                if len(inputs) != 1 or len(selected) != 1 or inputs[0]["index"] == selected[0]["index"]:
                    raise ValueError("Check VB-CABLE and the selected 48 kHz stereo output.")
                opts = dict(format=pa.paFloat32, channels=2, rate=RATE, frames_per_buffer=FRAMES, start=False)
                self.reader = self.api.open(**opts, input=True, input_device_index=inputs[0]["index"],
                                            stream_callback=self._read)
                self.writer = self.api.open(**opts, output=True, output_device_index=selected[0]["index"],
                                            stream_callback=self._write)
                self.line.output_latency = self.writer.get_output_latency()
                self.running = True
                self.reader.start_stream()
                self.writer.start_stream()
            if self.route.auto_route:
                self.lease = OutputLease()
                self.lease.start()
                self.check()
        except Exception:
            self.stop()
            raise

    def _read(self, data, frames, timing, flags):
        if not self.running or frames != FRAMES or not data:
            self.failure = "VB-CABLE input stopped."
            return None, pa.paAbort
        self.last_in = time.monotonic()
        self.line.push(data)
        mono = self.resampler.process(np.frombuffer(data, np.float32).reshape(-1, 2))
        if mono.size:
            self.level = rms_dbfs(mono)
            self.output.push(mono, self.last_in)
        return None, pa.paContinue

    def _write(self, data, frames, timing, flags):
        if not self.running or frames != FRAMES:
            self.failure = "Playback stopped."
            return bytes(frames * 8), pa.paAbort
        self.last_out = time.monotonic()
        return self.line.pull(), pa.paContinue

    def check(self):
        if self.lease:
            self.lease.check()
        if self.failure or time.monotonic() - min(self.last_in, self.last_out) > 2:
            raise RuntimeError(self.failure or "Audio device stopped responding.")
        if not self.reader.is_active() or not self.writer.is_active():
            raise RuntimeError("Audio device disconnected.")

    def stop(self):
        if self.lease:
            try:
                self.lease.stop()
            except Exception:
                log.exception("Playback restore failed; recovery helper will retry")
            self.lease = None
        self.running = False
        with _pa_lock:
            for stream in (self.reader, self.writer):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        log.exception("Could not close cable stream")
            self.reader = self.writer = None
            if self.api is not None:
                self.api.terminate()
                self.api = None
        if hasattr(self, "line"):
            self.line.queue.clear()
            self.line.history.clear()
            self.output.clear()
