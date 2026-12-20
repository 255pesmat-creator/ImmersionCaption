"""Bounded bridge from the local player to the existing ASR thread."""
import time
from .mixer import TimedQueue


class MediaSegment:
    # Shared caption scheduler interface. File positions are already in seconds.
    synchronized = True
    oldest = 0
    period = 1.

    def __init__(self, offset, tracks=None):
        from ..core.subtitles import SubtitleSession
        self.subtitles = SubtitleSession(tracks, offset) if tracks else None
        self.offset = offset
        self.output = TimedQueue()
        self.ended = False
        self.flushed = False
        self.valid = True
        self.paused = True
        self.caption_position = self.ready = self.processed = offset
        self.decoded = offset
        self.complete = False
        self.buffering = True

    def playable(self, position, target):
        """Start with a processing lead and never outrun unfinished phrases."""
        if self.complete:
            self.buffering = False
        elif self.buffering:
            self.buffering = self.processed - position < target or self.ready - position < 1.
        elif self.ready - position < .25:
            self.buffering = True
        return not self.buffering

    def progress(self, processed, ready, complete):
        self.processed = processed
        self.ready = ready
        self.complete = complete


class MediaSource:
    """Each seek invalidates queued samples and any inference still in flight."""
    def __init__(self, offset=0., tracks=None):
        self.tracks = tracks
        self.subtitle_source = bool(tracks and tracks.has_source)
        self.segment = MediaSegment(offset, tracks)

    def seek(self, seconds):
        old = self.segment
        old.valid = False
        self.segment = MediaSegment(seconds, self.tracks)
        old.output.clear()

    def push(self, audio):
        segment = self.segment
        if segment.valid and not segment.ended:
            segment.output.push(audio, time.monotonic())

    def start(self, selection):
        pass

    def stop(self):
        self.segment.valid = False
        self.segment.output.clear()

    def levels(self):
        return ()
