"""Display-only Latin spelling. Always use the source offsets for study actions."""
from functools import lru_cache
import re
import unicodedata

from .japanese import segment
from .kana import KANA
from .romaji import romanize

title = "Rōmaji"
glyph = "R"
tip = "Show hiragana and katakana in Latin letters. Keep kanji and romanize their readings."
script = "Rōmaji"
_RUN = re.compile(r"[ぁ-ゖァ-ヶーｦ-ﾟ゙゚]+")
_PARTICLES = {"は": "wa", "へ": "e", "を": "o"}


@lru_cache(maxsize=64)
def spans(text):
    result = []
    for t in segment(text):
        for match in _RUN.finditer(t.surface):
            a, b = t.start + match.start(), t.start + match.end()
            kana = unicodedata.normalize("NFKC", match.group()).translate(KANA)
            label = romanize(kana)
            if t.pos == "助詞" and match.group() == t.surface:
                label = _PARTICLES.get(kana, label)
            if not label:
                continue
            if a == t.start and a and text[a-1].isalnum():
                label = " " + label
            if b == t.end and b < len(text) and text[b].isalnum() and not _RUN.match(text, b):
                label += " "
            result.append((a, b, label))
    return tuple(result)


def reading(kana):
    return romanize(kana) or kana
