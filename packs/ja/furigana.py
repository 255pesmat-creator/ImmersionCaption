"""Pack-owned controls and alignment. Spans refer to source characters."""
import re

from .kana import KANA

OPTIONS = {
    "title": "Furigana",
    "enabled": ("Enable furigana", False),
    "script": ("Reading system", "Hiragana", ("Hiragana", "Katakana", "Rōmaji")),
    "size": ("Reading size", 50, 30, 90),
    "opacity": ("Reading opacity", 85, 10, 100),
    "feeds": ("Apply to", "Both", {"Original": ("original",), "Immersion": ("mixed",),
                                   "Both": ("original", "mixed")}),
}

_HAN = re.compile(r"[一-鿿㐀-䶿々〇豈-﫿𠀀-𲎯]+")
_KATA = str.maketrans({i: i + 96 for i in range(0x3041, 0x3097)})


def align(surface, reading):
    """Match literal kana around each run. Skip uncertain segmentation."""
    groups = list(_HAN.finditer(surface))
    if not groups or not reading:
        return
    pos = 0
    pattern = ""
    for group in groups:
        pattern += re.escape(surface[pos:group.start()].translate(KANA)) + "([ぁ-ゖー]+?)"
        pos = group.end()
    pattern += re.escape(surface[pos:].translate(KANA))
    match = re.fullmatch(pattern, reading.translate(KANA))
    if match:
        for group, kana in zip(groups, match.groups()):
            yield group.start(), group.end(), kana


def annotate(text, script, *, keyed=False):
    from .japanese import Japanese, segment
    from .romaji import romanize
    if not _HAN.search(text):
        return ()
    result = []
    tokens = segment(text)
    if keyed:
        # Retain identities alongside cached spans so toggles require no new tokenization.
        keys = [[Japanese.word_key(t)] for t in tokens]
        for i in range(len(tokens)):
            for j in range(i+2, min(len(tokens), i+4)+1):
                form = text[tokens[i].start:tokens[j-1].end]
                for k in range(i, j):
                    keys[k].append(form)
    for i, token in enumerate(tokens):
        if token.unknown:
            continue
        for start, end, kana in align(token.surface, token.reading):
            value = kana
            if script == "Katakana":
                value = kana.translate(_KATA)
            elif script == "Rōmaji":
                value = romanize(kana)
            if value:
                span = (token.start + start, token.start + end, value)
                result.append((*span, tuple(keys[i])) if keyed else span)
    return tuple(result)
