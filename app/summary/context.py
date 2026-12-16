"""Read-only, bounded recap inputs from captions already presented to the listener."""
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class Snapshot:
    clock: object
    captions: tuple

    @property
    def text(self):
        return '\n'.join(c[3] for c in self.captions)

    def current(self, newer):
        return (self.clock is newer.clock and bool(self.captions) and
                self.captions[-1] in newer.captions and
                all(c in newer.captions for c in self.captions))


def audible(clock):
    if clock is None:
        return float('inf')
    if not getattr(clock, 'valid', True) or getattr(clock, 'commands', None):
        return -1
    return clock.caption_position - getattr(clock, 'output_latency', 0.)


def should_defer(mode, clock, slow):
    if mode == "Responsive":
        return False
    if mode == "Conservative":
        return slow or under_pressure(clock)
    if clock is None:
        return False
    if hasattr(clock, 'ready'):
        return not clock.complete and clock.buffering
    return not clock.paused and (clock.starved or clock.waiting)


def still_heard(request, model, clock):
    """The captured text stays fixed even if it ages out of the rolling window."""
    if request.clock is not clock or not request.captions:
        return False
    uid, _, end, _ = request.captions[-1]
    if end > audible(clock) or uid > model.final_count:
        return False
    if model.review_key is not None and uid > model.review_key:
        return False
    oldest = model.final_count - len(model.finals) + 1
    for key, a, b, text in request.captions:
        if key >= oldest and (model.spans.get(key) != (a, b) or
                              clean_text(model.finals[key-oldest]) != text):
            return False
    return True


def under_pressure(clock):
    if clock is None:
        return False
    if hasattr(clock, 'ready'):
        return not clock.complete and (clock.buffering or clock.ready-clock.caption_position < 1.)
    return clock.starved or clock.waiting


def clean_text(text):
    return re.sub(r'\[[^\]]*\]|【[^】]*】', '', text).strip()


def snapshot(model, clock, first=0):
    limit = audible(clock)
    source = []
    size = 0
    for index, text in enumerate(reversed(model.finals)):
        uid = model.final_count - index
        if uid < first:
            break
        span = model.spans.get(uid)
        if not span or (model.review_key is not None and uid > model.review_key):
            continue
        start, end = span
        if end > limit or start < getattr(clock, 'offset', 0.):
            continue
        if clock is not None and start < clock.oldest * clock.period:
            break
        if clock is None and not source:
            limit = end
        if end <= limit-90 or len(source) >= 10 or size + len(text) > 900:
            break
        clean = clean_text(text)
        if any(c.isalnum() for c in clean):
            source.append((uid, start, end, clean))
            size += len(clean)+1
    return Snapshot(clock, tuple(reversed(source)))


def unanswered(text):
    return text.rstrip().rstrip('"”’」』').rstrip().endswith(('?', '？'))


def result_kind(source, text, finish):
    def numbers(value):
        return set(re.findall(r'\d+(?:[.:]\d+)*', unicodedata.normalize('NFKC', value)))
    if (not text or finish != 'stop' or len(text.split()) > 45 or unanswered(source)
            or unanswered(text) or numbers(text)-numbers(source)
            or re.search(r'(?:^|\s)(?:[A-Z]|Speaker \d+):\s', text)
            or text.lower().rstrip('.') in ('not enough information', 'the conversation is unclear')
            or (len(source.split()) > 12 and text.split() == source.split())):
        return 'excerpt'
    return 'summary'
