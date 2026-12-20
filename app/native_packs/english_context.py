"""English dialogue evidence only. Never rewrite the displayed or saved subtitle."""
import re

# Map common spoken variants to dictionary wording. The learning pack still
# decides whether a word is a valid sense and whether Japanese usage wins.
_VARIANTS = {
    "pricey": "expensive", "pricy": "expensive", "overpriced": "expensive",
    "costly": "expensive", "affordable": "inexpensive",
    "no big deal": "no problem", "no worries": "no problem",
    "no sweat": "no problem", "not a big deal": "not a problem",
    "took care of": "take care of", "taking care of": "take care of",
    "looked after": "look after", "hung up": "hang up",
    "turned off": "turn off", "turned on": "turn on",
    "got off": "get off",
    "brought": "bring",
    "threw": "throw", "chosen": "choose", "chose": "choose",
    "drove": "drive", "flew": "fly", "spoke": "speak",
    "told": "tell", "understood": "understand", "woke": "wake",
}
for _word in ("high", "tall", "short", "low", "cheap", "light", "bright", "dark",
              "fast", "slow", "strong", "weak", "cold", "warm", "long", "hard",
              "loud", "young", "old", "small", "heavy", "early", "easy", "happy"):
    _stem = _word[:-1] + "i" if _word.endswith("y") else _word
    for _suffix in ("er", "est"):
        _VARIANTS[_stem + _suffix] = _word

_WORDS = re.compile(r"\b(?:" + "|".join(map(re.escape, sorted(_VARIANTS, key=len, reverse=True))) + r")\b")
_LABEL = re.compile(r"(?:^|\s)(?:-\s*)?[A-Z][A-Z0-9 .'-]{0,24}:\s*")
_PRICE = re.compile(r"\bcost(?:s|ing)? (?:a fortune|an arm and a leg|too much)\b")


def dialogue(text):
    """Bound work even for malformed files containing many simultaneous cues."""
    if len(text) > 2048:
        return ""
    text = re.sub(r"\[[^\]]{1,120}\]|【[^】]{1,120}】|♪[^♪]{1,240}♪", " ", text)
    text = _LABEL.sub(" ", text)
    text = " ".join(text.casefold().replace("’", "'").split())
    text = re.sub(r"\((?:music|laughs?|laughter|sighs?|applause|gasps?|screams?)\)", " ", text)
    text = _PRICE.sub("expensive", text)
    return _WORDS.sub(lambda m: _VARIANTS[m[0]], text).strip()
