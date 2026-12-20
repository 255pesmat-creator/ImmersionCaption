"""Estimate word intervals from a subtitle and its existing 16 kHz PCM clip."""
import re

import numpy as np


def timing_units(text, module):
    weights = getattr(module, "timing_weights", None)
    if weights:
        return weights(text)
    if hasattr(module, "hover_words"):
        spans = module.hover_words(text)
    else:
        spans = (m.span() for m in re.finditer(r"\w+(?:['’]\w+)*", text))
    return [(a, b, max(1, b-a)) for a, b in spans]


def _regions(clip, duration):
    """Find sustained energy and pauses. Reject flat or incomplete recordings."""
    frames = len(clip) // 320
    if frames < 12 or abs(frames * .01 - duration) > .025:
        return None
    samples = np.frombuffer(clip, "<i2", frames * 160).reshape(-1, 160).astype(np.float32)
    rms = np.sqrt(np.mean(samples * samples, axis=1))
    floor, peak = np.percentile(rms, (10, 95))
    if peak < 40 or peak < floor * 1.8:
        return None
    threshold = min(peak * .55, max(peak * .045, floor * 1.45))
    active = rms > threshold
    # Ignore isolated clicks. Bridge brief closures within a spoken syllable.
    hits = np.flatnonzero(np.convolve(active.astype(np.int8), [1, 1, 1], "same") >= 2)
    if len(hits) < 6:
        return None
    cuts = np.flatnonzero(np.diff(hits) >= 11)
    starts = np.maximum(0, hits[np.r_[0, cuts + 1]] - 2) * .01
    ends = np.minimum(duration, (hits[np.r_[cuts, len(hits)-1]] + 3) * .01)
    return starts, ends


def estimate(text, clip, duration, module=None, *, activity=()):
    """Return relative word times for the existing source-character aligner."""
    if duration <= 0:
        return ()
    units = timing_units(text, module)
    if not units:
        return ()
    regions = tuple(map(np.asarray, zip(*activity))) if activity else _regions(clip, duration)
    if regions is None:
        starts, ends = np.array([0.]), np.array([duration])
    else:
        starts, ends = regions
    # Work in seconds of active audio. Assign a nearby pause to a single
    # boundary so adjacent words stop and resume on opposite sides of it.
    cumulative = np.cumsum(ends - starts)
    total = cumulative[-1]
    edges = np.cumsum([0.] + [weight for _, _, weight in units])
    edges *= total / edges[-1]
    edges[-1] = total
    if len(starts) == len(units) and np.all(ends - starts >= .09):
        # Distinct speech bursts with clear separation often correspond to
        # individual words. Avoid forcing a match across implausible durations.
        ratios = (ends - starts) / np.diff(edges)
        if np.all((ratios > .35) & (ratios < 2.8)):
            edges[1:] = cumulative
    pauses = cumulative[:-1]
    boundaries = range(1, len(units)) if len(pauses) else ()
    for i in boundaries:
        nearest = pauses[np.argmin(abs(pauses - edges[i]))]
        left = edges[i] - edges[i-1]
        right = edges[i+1] - edges[i]
        if -min(.2, left * .6) < nearest - edges[i] < min(.2, right * .6):
            edges[i] = nearest
    offsets = starts - np.r_[0., cumulative[:-1]]
    begin = edges[:-1] + offsets[np.searchsorted(pauses, edges[:-1], side="right")]
    finish = edges[1:] + offsets[np.searchsorted(pauses, edges[1:], side="left")]
    return tuple((float(a), min(float(b), duration), text[left:right])
                 for a, b, (left, right, _) in zip(begin, finish, units))
