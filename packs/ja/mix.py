"""Stable Japanese substitutions. All offsets refer to the untouched source."""
from dataclasses import replace
import re

from app.immersion.contracts import Pick, StudyLine
from .japanese import Token, segment
from .jmdict import Lexicon
from .context import (_PHRASES, _SHORT, _USAGE, _FOLLOWING, _contexts,
                      context_for, evidence, gloss, local_gloss)

_POLITE = {"お金", "お茶", "お酒", "お水", "お菓子", "お店", "お風呂", "お薬", "お弁当", "ご飯"}
_SKIP = {"ござる", "ある", "いる", "する", "なる", "出来る", "ない", "こと", "もの",
         "ため", "よう", "ところ", "そう", "これ", "それ", "あれ", "どう", "ちょっと"}


# Extra help keeps conjugations visible instead of replacing just a stem.
_BASIC = {
    "これ": "this", "それ": "that", "あれ": "that", "私": "I", "僕": "I",
    "彼": "he", "彼女": "she", "あなた": "you", "誰": "who", "どこ": "where",
    "この": "this", "その": "that", "あの": "that", "どの": "which",
    "いつ": "when", "なぜ": "why", "ちょっと": "a little", "とても": "very",
    "まだ": "still", "一緒": "together", "ゆっくり": "slowly", "いくら": "how much",
}
_ACTIONS = {"勉強": "study", "運動": "exercise", "旅行": "travel", "仕事": "work",
            "電話": "call", "練習": "practice", "説明": "explain", "料理": "cook",
            "質問": "ask", "予約": "reserve", "掃除": "clean", "確認": "check"}
_DEFAULTS = {
    "食べる": "eat", "行く": "go", "来る": "come", "帰る": "return",
    "歩く": "walk", "走る": "run", "話す": "speak", "言う": "say", "読む": "read",
    "書く": "write", "買う": "buy", "売る": "sell", "働く": "work", "休む": "rest",
    "寝る": "sleep", "起きる": "wake up", "待つ": "wait", "思う": "think", "考える": "think",
    "分かる": "understand", "知る": "know", "教える": "teach", "会う": "meet",
    "始まる": "begin", "終わる": "finish", "使う": "use", "作る": "make", "探す": "look for",
    "難しい": "difficult", "面白い": "interesting", "楽しい": "fun", "美味しい": "delicious",
    "嬉しい": "happy", "悲しい": "sad", "忙しい": "busy", "早い": "early",
    "大きい": "big", "小さい": "small", "新しい": "new", "古い": "old",
    "多い": "many", "少ない": "few", "長い": "long", "短い": "short",
}


def _expanded(text, tokens, entries):
    by_start = {t.start: (t, senses) for t, senses in entries}
    result = []
    end = 0
    for i, t in enumerate(tokens):
        if t.start < end:
            continue
        following = tokens[i+1:i+7]
        action = (t.surface in _ACTIONS and following and following[0].lemma == "する")
        if action:
            senses = [_ACTIONS[t.surface]]
        elif t.start in by_start:
            t, senses = by_start[t.start]
            if t.pos not in {"動詞", "形容詞"} or t.surface == t.lemma:
                result.append((t, senses))
                end = t.end
                continue
        elif t.surface in _BASIC and t.pos in {"代名詞", "連体詞", "副詞", "名詞"}:
            result.append((replace(t, assisted=True), [_BASIC[t.surface]]))
            end = t.end
            continue
        else:
            continue
        end = t.end
        reading = t.reading
        for k, tail in enumerate(following):
            if tail.start != end:
                break
            if not ((action and k == 0) or tail.pos == "助動詞"
                    or tail.surface in {"て", "で", "ながら"} and tail.pos == "助詞"
                    or tail.lemma in {"いる", "くれる", "くださる", "下さる", "しまう"}
                    and text[end-1:end] in {"て", "で"}):
                break
            end = tail.end
            reading += tail.reading
        result.append((replace(t, assisted=True, reading=reading, end=end, surface=text[t.start:end]), senses))
    return result


def analyze(text, *, expanded=False):
    with Lexicon() as lex:
        if lex.db is None:
            raise RuntimeError("Japanese dictionary not installed")
        entries = []
        tokens = segment(text) if expanded else None
        for t, senses in lex.analyze(text, tokens):
            if t.lemma == "気" and text[t.end:].startswith(("にし", "をつけ", "を付け")):
                continue
            if t.lemma in _SKIP or (not expanded and t.pos in {"動詞", "形容詞"} and t.surface != t.lemma):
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
        return _expanded(text, tokens, entries) if expanded else entries


def _candidate(text, token, senses, english, extra=False):
    local, matched = evidence(text, token, senses, english)
    if matched is None:  # Multiple incompatible senses in the same translation.
        return None
    if extra and not (local or matched):
        matched = _BASIC.get(token.surface) or _DEFAULTS.get(token.lemma)
    noun = token.pos == "名詞"
    if not (local or matched):
        # A kana-only homograph or a highly polysemous predicate needs evidence.
        if len(senses) > 1 and (not noun or not re.search("[一-鿿ァ-ヿ]", token.surface)):
            return None
        if len(senses) > 8 or (len(senses) > 5 and token.lemma in {"方", "話", "道", "物", "足"}):
            return None
        if token.lemma in {"加減", "結構"}:
            return None
    short = _SHORT.get(token.lemma)
    value = local or matched or short or ("problem" if token.lemma == "問題" else gloss(senses))
    if short and not (local or matched) and len(short) < len(value):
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
        if token.assisted and token.surface not in _BASIC:
            value = f"{token.surface} ({value})"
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
    kept = []
    for pick in getattr(previous, "picks", ()):
        token = pick.token
        if text[token.start:token.end] == token.surface:
            local = local_gloss(text, token)
            kept.append(replace(pick, value=local) if local and local != pick.value else pick)
    return _render(text, kept)


def _identity(pick):
    # Homographs with different readings, and distinct local verb senses, are separate.
    t = pick.token
    return (t.lemma, t.reading, pick.value if t.lemma in _USAGE or t.lemma in _FOLLOWING or t.lemma == "問題" else "")


def spacing(history, key, preferred=()):
    """Count completed captions once, even when the UI redraws or a draft changes."""
    seen = {}
    for n in range(max(1, key - 20), key):
        for lemma in {_identity(p) for p in getattr(history.get(n), "picks", ())}:
            seen.setdefault(lemma, []).append(n)
    weights = {}
    for lemma, positions in seen.items():
        age = key - positions[-1]
        interval = (3, 6, 10)[min(len(positions), 3) - 1]
        if lemma[0] in preferred:
            interval = 2  # Leave one intervening caption at ordinary densities.
        # A word earns a small review bonus only when it occurs naturally again.
        weights[lemma] = -12 if age < interval else 2 if age <= interval + 2 else 0
    return weights


def mix(text, entries, density, offset=0, english="", *, previous=None, recent=(), weights=None, preferred=()):
    if not density or not entries:
        return text
    base = sum(not t.assisted for t, _ in entries)
    def quota(n, rate):
        return ((offset + n)*rate + 99)//100 - (offset*rate + 99)//100
    count = quota(base, min(50, density))
    if not count and density <= 50:
        return text
    contexts = _contexts(text, english)
    weights = weights or {}
    choices = []
    for token, senses in entries:
        if token.assisted and density <= 50:
            continue
        context = context_for(text, token, contexts)
        pick = _candidate(text, token, senses, context, density > 50)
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
    if density > 50:
        # Scale the remaining half against usable hints, not rejected senses.
        count = min(count, len(choices))
        # Stagger rounding across short captions without changing it on redraw.
        rounding = (offset * 31 + 25) % 50
        count += ((len(choices)-count) * (density-50) + rounding) // 50
    if not count:
        return text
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
                     + 8 * ((p.token.lemma or p.token.surface) in preferred)
                     - 5 * (p.token.lemma in recent) + distance / 3)
            return (p.token.lemma not in used, score, -p.token.start)
        pick = max(remaining, key=priority)
        remaining.remove(pick)
        selected.append(pick)
        used.add(pick.token.lemma)
        for other in remaining:
            distances[other] = min(distances[other], abs(other.token.start - pick.token.start))
    return _render(text, sorted(selected, key=lambda p: p.token.start))
