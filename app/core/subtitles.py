"""Local timed text. No rendering of subtitle markup or remote references."""
from bisect import bisect_left
from collections import deque
from dataclasses import dataclass
import html
import re
from pathlib import Path

STAMP = r"(?:(\d{1,3}):)?([0-5]\d):([0-5]\d)[.,](\d{3})"
PAIR = re.compile(STAMP + r"\s*-->\s*" + STAMP + r"(?:\s+.*)?$")
LIMIT = 4 * 1024 * 1024


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


def clean(text):
    text = re.sub(r"<[^>]{1,256}>|\{\\[^}]{1,128}\}", "", text[:4096])
    return " ".join(html.unescape(text).split())[:1024]


def seconds(parts):
    h, m, s, ms = parts
    return int(h or 0)*3600 + int(m)*60 + int(s) + int(ms)/1000


def read(path):
    try:
        with Path(path).open("rb") as f:
            raw = f.read(LIMIT + 1)
        if len(raw) > LIMIT:
            return ()
        text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except (OSError, UnicodeError):
        return ()
    lines = iter(text.splitlines())
    cues = []
    for line in lines:
        match = PAIR.fullmatch(line.strip())
        if not match:
            continue
        start, end = seconds(match.groups()[:4]), seconds(match.groups()[4:])
        body = []
        for line in lines:
            if not line.strip():
                break
            body.append(line)
        value = clean(" ".join(body))
        if value and end > start:
            cues.append(Cue(start, end, value))
    return tuple(sorted(cues, key=lambda c: c.start))


def sidecar(path, codes, plain=False):
    root = Path(path).with_suffix("")
    for code in [*filter(None, codes), *([""] if plain else [])]:
        if code and not re.fullmatch("[a-zA-Z-]{2,12}", code):
            continue
        for suffix in (".srt", ".vtt"):
            file = Path(str(root) + ("." + code if code else "") + suffix)
            if file.is_file():
                cues = read(file)
                if cues:
                    return cues
    return ()


@dataclass(frozen=True)
class Tracks:
    language: str
    source: tuple = ()
    translation: tuple = ()
    embedded: int = -1
    translated_track: int = -1
    fallback: bool = False

    @property
    def has_source(self):
        return bool(self.source or self.embedded >= 0)

    @property
    def has_translation(self):
        return bool(self.translation or self.translated_track >= 0)


class Stream:
    """One queue per track per seek. Qt appends closed cues and the worker consumes them."""
    def __init__(self, cues, offset):
        self.cues = cues
        self.index = bisect_left(cues, max(0, offset - 60), key=lambda c: c.start)
        self.events = deque()
        self.open = None

    def change(self, at, text):
        if self.open:
            start, value = self.open
            if at > start:
                self.events.append(Cue(start, at, value))
        value = clean(text)
        self.open = (at, value) if value else None

    def take(self, until):
        while self.index < len(self.cues) and self.cues[self.index].start <= until:
            self.index += 1
            yield self.cues[self.index-1]
        while self.events and self.events[0].start <= until:
            yield self.events.popleft()


class SubtitleSession:
    """Use decoded audio for saved examples, never as a clock for displaying future lines."""
    def __init__(self, tracks, offset):
        self.tracks = tracks
        self.original = Stream(tracks.source, offset)
        self.translated = Stream(tracks.translation, offset)
        self.pending = deque()
        self.english = []
        self.context = ""
        self.pcm = bytearray()
        self.origin = round(offset*16000)
        self.offset = offset
        self.until = offset

    def match(self, start, end):
        """Match by shared media time, allowing split and spanning translations."""
        self.context = ""
        if end <= start:
            return ""
        self.english.extend(self.translated.take(end))
        self.english = [c for c in self.english if c.end > start]
        candidates = list(self.english)
        current = self.translated.open
        if current and current[0] < end:
            candidates.append(Cue(current[0], max(end, self.until), current[1]))
        lines = []
        evidence = []
        for cue in candidates:
            overlap = min(end, cue.end) - max(start, cue.start)
            shorter = min(end-start, cue.end-cue.start)
            if overlap >= .45 * shorter and (not lines or lines[-1] != cue.text):
                lines.append(cue.text)
                # A long English cue may cover several distinct speakers or
                # sentences. Display it but keep weak overlaps out of lookups.
                if overlap >= .6 * (cue.end - cue.start):
                    evidence.append(cue.text)
        self.context = " ".join(evidence) if len(evidence) == len(lines) else ""
        return " ".join(lines)

    def feed(self, audio, complete):
        import numpy as np
        self.pcm.extend((np.clip(audio, -1., 1.)*32767).astype("<i2").tobytes())
        self.until = (self.origin + len(self.pcm)//2)/16000
        self.pending.extend(self.original.take(self.until))
        while self.pending:
            cue = self.pending[0]
            # Allow both subtitle sinks to deliver their closing signal before pairing.
            grace = .55 if self.tracks.translated_track >= 0 else 0
            if not complete and min(cue.end + grace, cue.start+12) > self.until:
                break
            self.pending.popleft()
            if cue.end <= self.offset:
                continue
            translated = self.match(cue.start, cue.end)
            start = max(0, round(cue.start*16000)-self.origin)
            end = min(start+12*16000, round(cue.end*16000)-self.origin)
            if self.pending and cue.start < self.pending[0].start < cue.end:
                end = min(end, round(self.pending[0].start*16000)-self.origin)
            clip = bytes(self.pcm[start*2:end*2]) if end > start else b""
            yield cue, translated, clip
        self.english = [c for c in self.english if c.end >= self.until-15]
        drop = max(0, len(self.pcm)//2-16*16000)
        if drop:
            del self.pcm[:2*drop]
            self.origin += drop

    def ready(self):
        limit = self.pending[0].start if self.pending else self.until
        if self.original.open:
            limit = min(limit, self.original.open[0])
        return max(self.offset, limit)
