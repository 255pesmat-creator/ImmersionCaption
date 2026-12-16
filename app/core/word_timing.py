"""Align acoustic timestamps with source character ranges before rendering hints."""


def align(text, words, start, end, module=None):
    positions = [i for i, c in enumerate(text) if c.isalnum()]
    plain = "".join(text[i] for i in positions)
    cursor = 0
    spans = []
    times = {}
    for a, b, raw in words:
        token = "".join(c for c in raw if c.isalnum())
        if not token:
            continue
        left = plain.find(token, cursor)
        if left < 0:
            continue
        cursor = left + len(token)
        a, b = max(start, start + a), min(end, start + b)
        if b <= a:
            continue
        spans.append((positions[left], positions[cursor-1]+1))
        # Whisper may group multiple pack words into one measured interval.
        step = (b-a) / len(token)
        for n, i in enumerate(positions[left:cursor]):
            times[i] = (a+n*step, a+(n+1)*step)
    if hasattr(module, "hover_words"):
        spans = module.hover_words(text)
    result = []
    for left, right in spans:
        hits = [times[i] for i in range(left, right) if i in times]
        if hits:
            result.append((hits[0][0], hits[-1][1], left, right))
    return tuple(result)
