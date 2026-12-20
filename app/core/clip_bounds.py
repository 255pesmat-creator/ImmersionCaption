"""Save-time PCM slicing. Never changes caption timestamps or live playback."""

RATE = 16000


def speech_regions(pcm):
    """Conservative 5 ms activity windows. Return no evidence for flat recordings."""
    import numpy as np
    n = len(pcm)//160
    if n < 24:
        return ()
    x = np.frombuffer(pcm, '<i2', n*80).reshape(n, 80).astype(np.float32)
    rms = np.sqrt(np.mean(x*x, axis=1))
    floor, peak = np.percentile(rms, [7, 98])
    if peak < 40 or peak < floor*3:
        return ()
    threshold = max(8., peak*.005, floor*1.38)
    live = rms > threshold
    # Reject isolated clicks, keep weak consonants next to voiced frames.
    idx = np.flatnonzero(np.convolve(live.astype(np.int8), [1, 1, 1], 'same') >= 2)
    if len(idx) < 12:
        return ()
    cuts = np.flatnonzero(np.diff(idx) >= 12)
    starts = idx[np.r_[0, cuts+1]]*.005
    ends = (idx[np.r_[cuts, len(idx)-1]]+1)*.005
    return tuple((float(a), float(b)) for a, b in zip(starts, ends) if b-a >= .025)


def _bounds(example):
    if example.origin is None:
        return []
    return [(a-example.origin, b-example.origin, i, j) for a, b, i, j in example.timings
            if a < b and 0 <= i < j <= len(example.sentence)]


def _near(edge, intervals, left):
    """At an inter-word pause a start belongs on the right, an end on the left."""
    candidates = []
    for (_, a), (b, _) in zip(intervals, intervals[1:]):
        if a-.105 <= edge <= b+.105:
            target = b if left else a
            if abs(target-edge) <= .55:
                candidates.append(target)
    return min(candidates, key=lambda t:abs(t-edge), default=edge)


def _outer(example, spans, regions, duration):
    a, b = 0., duration
    if spans:
        outside = example.sentence[:spans[0][2]] + example.sentence[spans[-1][3]:]
        if not any(ch.isalnum() for ch in outside):
            a, b = spans[0][0], spans[-1][1]
    if not regions:
        return max(0., a-.06), min(duration, b+.08)
    first, last = regions[0][0], regions[-1][1]
    # A caption may start before speech, or hold through a long trailing pause.
    # Allow measured timings to exclude unrelated speech outside the caption.
    if a <= first+.23:
        a = min(a+.025, first) if a > .005 else first
    if b >= last-.23:
        b = max(b-.035, last) if b < duration-.005 else last
    return max(0., a-.035), min(duration, b+.045)


def _word(spans, entry, regions, duration):
    if not entry:
        return None
    hits = [(a, b, i, j) for a, b, i, j in spans if entry.start <= i < j <= entry.end]
    if not hits or hits[0][2] != entry.start or hits[-1][3] != entry.end:
        return None
    a, b = hits[0][0], hits[-1][1]
    if not regions:
        return a-.035, b+.055
    left = _near(a, regions, True)
    right = _near(b, regions, False)
    if hits[0] == spans[0] and a <= regions[0][0]+.23:
        left = regions[0][0]
    if hits[-1] == spans[-1] and b >= regions[-1][1]-.23:
        right = regions[-1][1]
    if right-left < .045 or left >= b or right <= a:
        left, right = a, b
    # A measured gap between words is already a boundary. Avoid snapping
    # inward across a quiet consonant. Contiguous cue starts can span pauses.
    left = min(left, a+.015) if a > .005 else left
    if b < duration-.005 and (spans[0][0] > .005 or not any(abs(c-b)<.001 for c, _, _, _ in spans)):
        right = max(right, b-.03)
    # Keep a small safety margin at known boundaries and a larger one
    # where speech detection adjusted an edge.
    return left-(.02 if left == a else .035), right+(.025 if right == b else .055)


def extract_clips(example, entry=None):
    """Return two slices of the original recording, analysing the sentence only once."""
    pcm = example.pcm
    if not pcm:
        return b"", b""
    duration = len(pcm)/(2*RATE)
    regions = example.activity if example.activity is not None else speech_regions(pcm)
    spans = _bounds(example)
    start, end = _outer(example, spans, regions, duration)
    if end-start < .1 or len(pcm)<3840:
        start, end = 0., duration
    lo, hi = round(start*RATE), round(end*RATE)
    sentence = pcm[2*lo:2*hi]
    word = b""
    bounds = _word(spans, entry, regions, duration)
    if bounds:
        left = max(lo, round(bounds[0]*RATE))
        right = min(hi, round(bounds[1]*RATE))
        if 800 <= right-left <= 160000:
            word = pcm[2*left:2*right]
    return sentence, word
