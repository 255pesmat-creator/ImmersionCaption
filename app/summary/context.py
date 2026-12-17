"""Read-only, bounded recap inputs from captions already presented to the listener."""
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class Snapshot:
    clock: object
    captions: tuple
    partial_key: int | None = None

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


def should_defer(mode, clock, slow, *, paused=None):
    if paused is None:
        paused = getattr(clock, "paused", False)
    if mode == "Responsive" or paused:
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
        if key < oldest:
            continue
        span = model.spans.get(key)
        original = clean_text(model.finals[key-oldest])
        if key == request.partial_key:
            if not span or span[0] != a or span[1] < b or not original.startswith(text):
                return False
        elif span != (a, b) or original != text:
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


def snapshot(model, clock, first=0, *, timings=None, history=False):
    partial_key = None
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
        if start >= limit or start < getattr(clock, "offset", 0.):
            continue
        if not history and clock is not None and start < clock.oldest * clock.period:
            break
        if end > limit:
            # Only the timed prefix is safe when paused during the first phrase.
            if not timings or not getattr(clock, "paused", False) or source:
                continue
            heard = []
            for _, stop, _, right in timings.get(uid, ()):
                if stop > limit:
                    break
                heard.append((stop, right))
            if not heard:
                continue
            end, right = heard[-1]
            text = text[:right]
            partial_key = uid
        clean = clean_text(text)
        if not any(c.isalnum() for c in clean):
            continue
        # Anchor the window to the last audible phrase, even after a long silence.
        if source and (end <= source[0][2]-90 or len(source) >= 10 or size + len(clean) > 900):
            break
        if len(clean) > 900:
            clean = clean[:900]
            partial_key = uid
        source.append((uid, start, end, clean))
        size += len(clean)+1
    return Snapshot(clock, tuple(reversed(source)), partial_key)


def unanswered(text):
    return text.rstrip().rstrip('"”’」』').rstrip().endswith(('?', '？'))


def result_kind(source, text, finish):
    def numbers(value):
        return set(re.findall(r'\d+(?:[.:]\d+)*', unicodedata.normalize('NFKC', value)))
    if (not text.strip() or finish != 'stop' or len(text.split()) > 45
            or (unanswered(source) and not text.lower().startswith(("someone asks ", "someone asks,")))
            or (unanswered(text) and not unanswered(source)) or numbers(text)-numbers(source)
            or re.search(r'(?:^|\s)(?:[A-Z]|Speaker \d+):\s', text)
            or text.lower().rstrip('.') in ('not enough information', 'the conversation is unclear')
            or " ".join(text.split()).casefold() == " ".join(source.split()).casefold()):
        return 'excerpt'
    return 'summary'


def brief(request, translations):
    """Last resort: extract a few topic terms, never an unvalidated model answer."""
    from collections import Counter
    terms = Counter()
    ignored = set("this that about there their would should could from with what when where which "
                  "will have been they them then some just your someone speaker says asks".split())
    for key, _, _, line in request.captions:
        # An English translation of a partial line can reveal its unheard ending.
        if key != request.partial_key:
            line = translations.get(key) or line
        words = re.findall(r"[A-Za-z]{4,}|[一-鿿]{2,}|[ァ-ヿー]{3,}", line)
        terms.update(w for w in words if w.casefold() not in ignored)
    topics = ", ".join(word for word, _ in terms.most_common(3))
    if unanswered(request.text):
        return f"A question was raised about {topics}." if topics else "A question was raised."
    if topics:
        return f"The discussion mentions {topics}."
    return "There is a brief spoken exchange, but its topic is unclear."
