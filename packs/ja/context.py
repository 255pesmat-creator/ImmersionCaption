"""Sentence-local evidence shared by Japanese inline hints and dictionary lookups."""
from functools import lru_cache
import re

# Local object/verb readings are stronger evidence than a word elsewhere in the
# English transcript. Keep particles intact and only replace complete forms.
_USAGE = {
    "かける": {"電話を": "call", "鍵を": "lock", "眼鏡を": "wear", "メガネを": "wear", "時間を": "spend", "コートを": "hang"},
    "飲む": {"薬を": "take", "水を": "drink", "お茶を": "drink", "酒を": "drink"},
    "乗る": {"電車に": "board", "バスに": "board", "飛行機に": "board"},
    "見る": {"夢を": "dream", "映画を": "watch", "テレビを": "watch", "動画を": "watch"},
    "読む": {"本を": "read", "新聞を": "read"},
    "降る": {"雨が": "fall", "雪が": "fall"},
    "下ろす": {"お金を": "withdraw", "現金を": "withdraw", "荷物を": "unload"},
    "撮る": {"写真を": "take", "動画を": "record"},
    "開ける": {"窓を": "open", "ドアを": "open", "箱を": "open"},
    "切る": {"電話を": "hang up", "電源を": "turn off", "野菜を": "cut"},
    "履く": {"靴を": "put on", "靴下を": "put on"},
    "降りる": {"電車を": "get off", "バスを": "get off"},
    "曲がる": {"右に": "turn", "左に": "turn"},
    "消す": {"電気を": "turn off", "火を": "put out", "文字を": "erase"},
    "つける": {"電気を": "turn on", "テレビを": "turn on"},
    "脱ぐ": {"靴を": "take off", "上着を": "take off"},
    "差す": {"傘を": "put up"},
    "渡る": {"橋を": "cross", "道を": "cross"},
    "引く": {"風邪を": "catch", "線を": "draw", "ドアを": "pull", "辞書を": "consult"},
    "出る": {"電話に": "answer", "家を": "leave", "駅を": "leave", "試合に": "participate"},
    "重い": {"荷物が": "heavy", "かばんが": "heavy", "バッグが": "heavy", "体が": "heavy",
           "病気が": "serious", "症状が": "serious", "責任が": "heavy"},
    "軽い": {"荷物が": "light", "かばんが": "light", "症状が": "mild", "けがが": "minor"},
    "明るい": {"部屋が": "bright", "空が": "bright", "照明が": "bright", "性格が": "cheerful"},
    "暗い": {"部屋が": "dark", "空が": "dark", "道が": "dark", "性格が": "gloomy"},
    "高い": {"背が": "tall", "身長が": "tall", "家賃が": "expensive", "料金が": "expensive",
           "値段が": "high", "山が": "high", "声が": "high-pitched", "気温が": "high"},
    "低い": {"背が": "short", "身長が": "short", "声が": "low-pitched", "気温が": "low"},
    "焼く": {"魚を": "grill", "肉を": "grill", "ケーキを": "bake", "クッキーを": "bake", "紙を": "burn"},
    "開く": {"本を": "open", "窓を": "open", "会議を": "hold", "店を": "open"},
    "上がる": {"値段が": "rise", "物価が": "rise", "気温が": "rise", "雨が": "stop"},
    "払う": {"お金を": "pay", "代金を": "pay", "料金を": "pay", "家賃を": "pay", "ほこりを": "brush off"},
    "直す": {"間違いを": "correct", "誤りを": "correct", "自転車を": "repair", "車を": "repair",
           "時計を": "repair", "パソコンを": "repair"},
    "かかる": {"何分": "take", "電話が": "come in", "時間が": "take", "お金が": "cost", "費用が": "cost"},
    "通う": {"学校に": "attend", "大学に": "attend", "会社に": "commute to"},
    "取る": {"休みを": "take", "予約を": "make", "メモを": "take", "席を": "reserve", "点を": "score"},
    "入る": {"部屋に": "enter", "店に": "enter", "クラブに": "join", "チームに": "join", "会社に": "join"},
    "聞く": {"曲を": "listen to", "音楽を": "listen to", "ラジオを": "listen to", "名前を": "ask", "道を": "ask about",
           "話を": "listen to", "意見を": "ask for"},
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
    "take": ("took", "taken"), "pay": ("paid",), "hold": ("held",),
    "rise": ("rose", "risen"), "catch": ("caught",), "teach": ("taught",),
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


def _match(senses, english, *, conflict=""):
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
        return conflict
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


_FOLLOWING = {
    "何分": {"かか": "how many minutes", "掛か": "how many minutes"},
    "クラブ": {"に入": "club", "に加": "club", "の部員": "club"},
    "話": {"の続き": "story", "をする": "conversation"},
    "道": {"を聞": "way", "に迷": "way", "を渡": "road", "を歩": "road"},
    "頭": {"が痛": "head", "を洗": "head"},
    "手": {"を洗": "hand", "を挙": "hand", "を貸": "hand", "を握": "hand"},
    "声": {"が高": "voice", "が低": "voice", "を出": "voice", "が聞": "voice"},
    "風邪": {"を引": "cold", "をひ": "cold"},
    "薬": {"を飲": "medicine", "をの": "medicine"},
    "水": {"を飲": "water", "をの": "water"},
}


def _noun_context(text, token):
    """Prefer nearby Japanese cues over unrelated English in the same caption."""
    if token.lemma not in {"問題", "背"} and token.lemma not in _FOLLOWING:
        return ""
    before = text[max(0, token.start - 12):token.start].rstrip()
    after = text[token.end:token.end + 16].lstrip()
    if token.lemma == "背":
        return "height" if re.match(r"[がはもの]\s*(?:(?:とても|すごく|かなり|少し|ちょっと|もっと|非常に)\s*)?[高低]", after) else ""
    if token.lemma != "問題":
        return next((value for prefix, value in _FOLLOWING[token.lemma].items()
                     if after.startswith(prefix)), "")
    if (re.search(r"(?:試験|テスト|クイズ|入試|小テスト|練習)の?$", before)
            or re.match(r"(?:に\s*(?:答|回答)|の\s*(?:正解|解答|答え)|を\s*出題)", after)):
        return "question"
    if re.match(r"(?:(?:に?は|が|も|なんて)\s*)?(?:な[いくかけ]|無[いくかけし]|なし|ある|あり|あった|ござい)"
                r"|(?:を|の)\s*解決|に\s*な[るっり]|だ(?:$|[よね。！])|です", after):
        return "problem"
    return ""


def _contexts(text, english):
    """Align by sentence only when boundaries agree. Avoid guessing across sentences."""
    if not english:
        return [(len(text), "")]
    parts = list(re.finditer(r"[^。！？!?]+[。！？!?]*", text))
    translations = [s.strip() for s in re.split(r"(?<=[.!?])\s+", english) if s.strip()]
    if len(parts) != len(translations):
        return [(len(text), "")]
    return [(part.end(), en) for part, en in zip(parts, translations)]


def local_gloss(text, token):
    phrase = _PHRASES.get(token.lemma)
    if phrase:
        return phrase
    rules = _USAGE.get(token.lemma)
    if rules:
        # Bounded lookback. Never cross punctuation or another clause.
        left = "".join(text[max(0, token.start - 24):token.start].split())
        left = re.sub(r"(?:とても|すごく|かなり|少し|ちょっと|もっと|非常に|ゆっくり)$", "", left)
        for suffix, sense in rules.items():
            # Subject が can become topical は, additive も, or attributive の.
            if left.endswith(suffix) or (suffix.endswith("が") and left[-1:] in ("は", "も", "の")
                                         and left[:-1].endswith(suffix[:-1])):
                return sense
    return _noun_context(text, token)


def context_for(text, token, contexts):
    """A single English gloss cannot be assigned reliably to two identical words."""
    start = 0
    for end, english in contexts:
        if token.start < end:
            if english and text.count(token.surface, start, end) > 1:
                return ""
            return english
        start = end
    return ""


def evidence(text, token, senses, english):
    local = local_gloss(text, token)
    if english and token.lemma in {"クラブ", "入る"} and re.search(r"\bnightclubs?\b", english, re.I):
        if token.lemma == "クラブ" and local == "club":
            local = "nightclub"
        elif token.lemma == "入る" and text[:token.start].endswith("クラブに"):
            local = "enter"
    matched = _match(senses, english, conflict=None) if english and not local else ""
    return local, matched


def contextual_gloss(text, token, senses, english):
    context = context_for(text, token, _contexts(text, english)) if english else ""
    local, matched = evidence(text, token, senses, context)
    return local or matched or ""


def rank_senses(senses, hint):
    """Keep all source definitions, promoting the one that explains the cue."""
    if not hint:
        return senses
    def explains(sense):
        return any(value.casefold() == hint.casefold() for value, _ in _options(sense))
    return list(dict.fromkeys([hint, *sorted(senses, key=explains, reverse=True)]))
