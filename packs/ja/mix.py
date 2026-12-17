"""Stable Japanese substitutions. All offsets refer to the untouched source."""
from dataclasses import replace
import re

from app.immersion.contracts import Pick, StudyLine
from .japanese import Token
from .jmdict import Lexicon
from .context import (_PHRASES, _SHORT, _USAGE, _FOLLOWING, _contexts,
                      context_for, evidence, gloss, local_gloss)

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


def _candidate(text, token, senses, english):
    local, matched = evidence(text, token, senses, english)
    if matched is None:  # Multiple incompatible senses in the same translation.
        return None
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
    count = ((offset + len(entries)) * density + 99) // 100 - (offset * density + 99) // 100
    if not count:
        return text
    contexts = _contexts(text, english)
    weights = weights or {}
    choices = []
    for token, senses in entries:
        context = context_for(text, token, contexts)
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
