"""Stable Japanese substitutions. All offsets refer to the untouched source."""
from dataclasses import replace
from functools import lru_cache
import re

from app.immersion.contracts import Pick, StudyLine
from .japanese import Token
from .jmdict import Lexicon


# Local object/verb readings are stronger evidence than a word elsewhere in the
# English transcript. Keep particles intact and only replace complete forms.
_USAGE = {
    "かける": {"眼鏡を": "wear", "メガネを": "wear", "時間を": "spend", "コートを": "hang"},
    "飲む": {"薬を": "take", "水を": "drink", "お茶を": "drink", "酒を": "drink"},
    "乗る": {"電車に": "board", "バスに": "board", "飛行機に": "board"},
    "見る": {"映画を": "watch", "テレビを": "watch", "動画を": "watch"},
    "読む": {"本を": "read", "新聞を": "read"},
    "降る": {"雨が": "fall", "雪が": "fall"},
    "下ろす": {"お金を": "withdraw", "現金を": "withdraw", "荷物を": "unload"},
    "引く": {"風邪を": "catch", "線を": "draw", "ドアを": "pull"},
    "取る": {"休みを": "take", "予約を": "make", "メモを": "take"},
    "撮る": {"写真を": "take", "動画を": "record"},
    "開ける": {"窓を": "open", "ドアを": "open", "箱を": "open"},
    "聞く": {"音楽を": "listen to", "名前を": "ask", "道を": "ask about"},
    "切る": {"電話を": "hang up", "電源を": "turn off", "野菜を": "cut"},
    "履く": {"靴を": "put on", "靴下を": "put on"},
    "降りる": {"電車を": "get off", "バスを": "get off"},
    "曲がる": {"右に": "turn", "左に": "turn"},
    "消す": {"電気を": "turn off", "火を": "put out", "文字を": "erase"},
    "つける": {"電気を": "turn on", "テレビを": "turn on"},
    "脱ぐ": {"靴を": "take off", "上着を": "take off"},
    "差す": {"傘を": "put up"},
    "入る": {"部屋に": "enter", "店に": "enter"},
    "渡る": {"橋を": "cross", "道を": "cross"},
}
_PHRASES = {"電話をかける": "make a call", "鍵をかける": "lock up",
            "風邪を引く": "catch a cold", "写真を撮る": "take a photo",
            "道を聞く": "ask directions", "電話を切る": "hang up",
            "気をつける": "be careful", "気を付ける": "be careful",
            "お腹が空く": "get hungry", "時間がかかる": "take time",
            "席を立つ": "leave one's seat", "約束を守る": "keep a promise",
            "電話に出る": "answer the phone", "お風呂に入る": "take a bath",
            "手を貸す": "lend a hand", "役に立つ": "be useful"}
# Short, unambiguous inline forms. Leave the full translation untouched.
_SHORT = {"新幹線": "bullet train", "交差点": "intersection", "高校生": "high school student", "駅": "station", "写真": "photo", "自転車": "bike", "携帯電話": "phone",
          "飛行機": "plane", "朝ご飯": "breakfast", "晩ご飯": "dinner"}
_POLITE = {"お金", "お茶", "お酒", "お水", "お菓子", "お店", "お風呂", "お薬", "お弁当", "ご飯"}
_SKIP = {"ござる", "ある", "いる", "する", "なる", "出来る", "ない", "こと", "もの",
         "ため", "よう", "ところ", "そう", "これ", "それ", "あれ", "どう", "ちょっと"}


def analyze(text):
    with Lexicon() as lex:
        if lex.db is None:
            raise RuntimeError("Japanese dictionary not installed")
        entries = []
        for t, senses in lex.analyze(text):
            if t.lemma == "気" and text[t.end:].startswith(("にし", "をつけ", "を付け")):
                continue
            if t.lemma in _SKIP or (t.pos in {"動詞", "形容詞"} and t.surface != t.lemma):
                continue
            if t.pos == "動詞" and t.subtype == "非自立可能" and text[:t.start].endswith(("て", "で")):
                continue
            if entries:
                first = entries[-1][0]
                phrase = text[first.start:t.end]
                if phrase in _PHRASES:
                    entries[-1] = (replace(t, start=first.start, surface=phrase, lemma=phrase,
                                           reading=""), [_PHRASES[phrase]])
                    continue
            if t.start and text[t.start-1:t.end] in _POLITE:
                t = replace(t, start=t.start-1, surface=text[t.start-1:t.end])
            entries.append((t, senses))
        return entries


@lru_cache(maxsize=2048)
def _options(sense):
    values = []
    for raw in sense.split("; "):
        obj = re.fullmatch(r"to (?:make|take|give|have) \((?:a |an )?([a-z]+)\)", raw)
        if obj:
            values.append((obj[1], True))
            continue
        value = raw
        while "(" in value:
            short = re.sub(r"\([^()]*\)", "", value)
            if short == value:
                break
            value = short
        value = " ".join(value.split()).removeprefix("to ")
        if value and len(value) <= 25 and len(value.split()) <= 4 and not re.search(r"\.\.\.|[();/]", value):
            values.append((value, False))
    return values


_IRREGULAR = {
    "see": ("saw", "seen"), "eat": ("ate", "eaten"), "drink": ("drank", "drunk"),
    "write": ("wrote", "written"), "wear": ("wore", "worn"), "buy": ("bought",),
    "hear": ("heard",), "leave": ("left",), "ride": ("rode", "ridden"),
    "run": ("ran", "running"), "go": ("went", "gone"), "child": ("children",),
    "foot": ("feet",), "tooth": ("teeth",), "person": ("people",),
}


@lru_cache(maxsize=2048)
def _forms(key, verb):
    stem, _, tail = key.partition(" ")
    forms = {stem, *_IRREGULAR.get(stem, ())}
    if re.search(r"[^aeiou]y$", stem):
        forms.add(stem[:-1] + "ies")
    elif stem.endswith(("sh", "ch", "x", "s", "z")):
        forms.add(stem + "es")
    else:
        forms.add(stem + "s")
    if verb and stem not in _IRREGULAR:
        forms.add(stem + "d" if stem.endswith("e") else
                  stem[:-1] + "ied" if re.search(r"[^aeiou]y$", stem) else stem + "ed")
    if verb:
        forms.add(stem.removesuffix("e") + "ing")
    return tuple(f" {word} {tail} " if tail else f" {word} " for word in forms)


def _match(senses, english):
    """Use only whole words. Prefer specific phrases and reject conflicting senses."""
    words = " " + " ".join(re.findall(r"[\w'-]+", english.casefold())) + " "
    matches = {}
    for i, sense in enumerate(senses):
        for value, _ in _options(sense):
            key = value.casefold()
            if len(key) < 3 or key in {"the", "and", "this", "that", "one", "have", "make", "take"}:
                continue
            if any(form in words for form in _forms(key, sense.startswith("to "))):
                matches.setdefault(value, i)
    if not matches:
        return ""
    best = max(matches, key=lambda v: len(v.split()))
    if any(i != matches[best] and v not in best.split() for v, i in matches.items()):
        return ""
    return best


def gloss(senses, english=""):
    if not senses:
        return ""
    if english:
        match = _match(senses, english)
        if match:
            return match
        if len(senses) > 1:
            return ""
    return next((v for v, context_only in _options(senses[0]) if not context_only), "")


def _candidate(text, token, senses, english):
    local = next((v for suffix, v in _USAGE.get(token.lemma, {}).items()
                  if text[:token.start].endswith(suffix)), "")
    local = _PHRASES.get(token.lemma, local)
    matched = _match(senses, english) if english and not local else ""
    noun = token.pos == "名詞"
    if not (local or matched):
        # A kana-only homograph or a highly polysemous predicate needs evidence.
        if len(senses) > 1 and (not noun or not re.search("[一-鿿ァ-ヿ]", token.surface)):
            return None
        if len(senses) > 8:
            return None
    short = _SHORT.get(token.lemma)
    value = local or matched or short or gloss(senses)
    if short and not local and len(short) < len(value):
        value = short
    if not value:
        return None
    score = (6 if noun else 2) + (3 if local or matched else 0) + (2 if len(senses) == 1 else 0)
    # Favor concrete, compact hints and locally supported actions over time fillers.
    if local:
        score += 5
    score -= min(3, len(value.split()) - 1)
    if token.lemma in {"今日", "昨日", "明日", "今", "時間"}:
        score -= 6
    if token.subtype == "慣用句":
        score += 3
    if token.lemma in _PHRASES:
        score += 4
    return Pick(token, value, score)


def _render(text, picks):
    spans, cursor, result = [], 0, ""
    for pick in picks:
        token, value = pick.token, pick.value
        result += text[cursor:token.start]
        if result and result[-1].isascii() and result[-1].isalnum():
            result += " "
        spans.append((len(result), len(result) + len(value)))
        result += value
        cursor = token.end
    line = StudyLine(result + text[cursor:])
    line.source = text
    line.spans = tuple(spans)
    line.picks = tuple(picks)
    return line


def carry(text, previous):
    """Keep only still-identical source spans while waiting for the new analysis."""
    return _render(text, [p for p in getattr(previous, "picks", ())
                          if text[p.token.start:p.token.end] == p.token.surface])


def _identity(pick):
    # Homographs with different readings, and distinct local verb senses, are separate.
    t = pick.token
    return (t.lemma, t.reading, pick.value if t.lemma in _USAGE else "")


def spacing(history, key):
    """Count completed captions once, even when the UI redraws or a draft changes."""
    seen = {}
    for n in range(max(1, key - 20), key):
        for lemma in {_identity(p) for p in getattr(history.get(n), "picks", ())}:
            seen.setdefault(lemma, []).append(n)
    weights = {}
    for lemma, positions in seen.items():
        age = key - positions[-1]
        interval = (3, 6, 10)[min(len(positions), 3) - 1]
        # A word earns a small review bonus only when it occurs naturally again.
        weights[lemma] = -12 if age < interval else 2 if age <= interval + 2 else 0
    return weights


def _contexts(text, english):
    """Align by sentence only when boundaries agree. Avoid guessing across sentences."""
    parts = list(re.finditer(r"[^。！？!?]+[。！？!?]*", text))
    translations = [s.strip() for s in re.split(r"(?<=[.!?])\s+", english) if s.strip()]
    if len(parts) != len(translations):
        return [(len(text), english if len(parts) <= 1 else "")]
    return [(part.end(), en) for part, en in zip(parts, translations)]


def mix(text, entries, density, offset=0, english="", *, previous=None, recent=(), weights=None):
    if not density or not entries:
        return text
    count = ((offset + len(entries)) * density + 99) // 100 - (offset * density + 99) // 100
    if not count:
        return text
    contexts = _contexts(text, english)
    weights = weights or {}
    choices = []
    for token, senses in entries:
        context = next((en for end, en in contexts if token.start < end), "")
        pick = _candidate(text, token, senses, context)
        if pick and (density > 50 or weights.get(_identity(pick), 0) >= 0):
            choices.append(pick)
    if density < 100:
        # A repeated word in one sentence gets one hint. Keep its strongest context.
        unique = {}
        for pick in choices:
            key = _identity(pick)
            if key not in unique or pick.score > unique[key].score:
                unique[key] = pick
        choices = sorted(unique.values(), key=lambda p: p.token.start)
    # Preserve the selected source word, but allow a better-supported meaning.
    pinned = [p.token for p in getattr(previous, "picks", ())]
    selected, remaining = [], list(choices)
    for old in pinned[:count]:
        # Whisper sometimes inserts punctuation before a previously selected word.
        same = [p for p in remaining if (p.token.lemma, p.token.surface, p.token.reading)
                == (old.lemma, old.surface, old.reading)]
        if same:
            pick = min(same, key=lambda p: abs(p.token.start - old.start))
            selected.append(pick)
            remaining.remove(pick)
    used = {p.token.lemma for p in selected}
    if count >= len(choices):
        return _render(text, choices)
    distances = {p: min((abs(p.token.start - q.token.start) for q in selected), default=12)
                 for p in remaining}
    while len(selected) < count and remaining:
        def priority(p):
            distance = min(distances[p], 12)
            score = (p.score + weights.get(_identity(p), 0)
                     - 5 * (p.token.lemma in recent) + distance / 3)
            return (p.token.lemma not in used, score, -p.token.start)
        pick = max(remaining, key=priority)
        remaining.remove(pick)
        selected.append(pick)
        used.add(pick.token.lemma)
        for other in remaining:
            distances[other] = min(distances[other], abs(other.token.start - pick.token.start))
    return _render(text, sorted(selected, key=lambda p: p.token.start))
