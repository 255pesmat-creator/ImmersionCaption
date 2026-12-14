"""Kana-based Hepburn-style spelling, keeping written vowel pairs (e.g. toukyou)."""
_TABLE = {}
for kana, sounds in (
    ("あいうえお", "a i u e o"), ("かきくけこ", "ka ki ku ke ko"),
    ("がぎぐげご", "ga gi gu ge go"), ("さしすせそ", "sa shi su se so"),
    ("ざじずぜぞ", "za ji zu ze zo"), ("たちつてと", "ta chi tsu te to"),
    ("だぢづでど", "da ji zu de do"), ("なにぬねの", "na ni nu ne no"),
    ("はひふへほ", "ha hi fu he ho"), ("ばびぶべぼ", "ba bi bu be bo"),
    ("ぱぴぷぺぽ", "pa pi pu pe po"), ("まみむめも", "ma mi mu me mo"),
    ("やゆよ", "ya yu yo"), ("らりるれろ", "ra ri ru re ro"),
    ("わゐゑをんゔ", "wa i e o n vu"), ("ぁぃぅぇぉゃゅょゎゕゖ", "a i u e o ya yu yo wa ka ke"),
):
    _TABLE.update(zip(kana, sounds.split(), strict=True))
for base, stem in zip("きぎしじちぢにひびぴみり", "ky gy sh j ch j ny hy by py my ry".split(), strict=True):
    for little, vowel in zip("ゃゅょぇ", "auoe"):
        _TABLE[base + little] = stem + vowel
for base, stem in zip("ふゔつうくぐ", "f v ts w kw gw".split(), strict=True):
    for little, vowel in zip("ぁぃぇぉ", "aieo"):
        _TABLE[base + little] = stem + vowel
_TABLE.update({"てぃ":"ti", "でぃ":"di", "とぅ":"tu", "どぅ":"du", "てゅ":"tyu",
               "でゅ":"dyu", "いぇ":"ye", "ふゅ":"fyu", "ゔゅ":"vyu", "くゎ":"kwa", "ぐゎ":"gwa"})


def romanize(kana):
    out = ""
    i = 0
    double = nasal = False
    while i < len(kana):
        char = kana[i]
        pair = kana[i:i+2]
        i += 1
        if char == "っ":
            double = True
            continue
        if char == "ー":
            if out and out[-1] in "aeiou":
                out += out[-1]
            continue
        if len(pair) == 2 and pair in _TABLE:
            sound = _TABLE[pair]
            i += 1
        else:
            sound = _TABLE.get(char)
        if not sound:
            return ""
        if nasal and sound[0] in "aeiouy":
            out += "'"
        if double and sound[0] not in "aeioun":
            out += "t" if sound.startswith("ch") else sound[0]
        out += sound
        double = False
        nasal = char == "ん"
    return out
