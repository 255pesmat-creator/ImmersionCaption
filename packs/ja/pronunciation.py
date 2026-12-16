"""Japanese reading selection and lazy, CPU-only synthesis."""
from functools import lru_cache

import re

example = "映画 [エイガ].wav"
component = "voice"
name = "Mei • Japanese offline voice"


def reading(entry):
    if entry.pos == "助詞" and entry.word in ("は", "へ", "を"):
        return {"は": "ワ", "へ": "エ", "を": "オ"}[entry.word]
    kana = dict(entry.pronunciations).get("Katakana", "")
    return kana if re.fullmatch("[ァ-ヴー]{1,48}", kana) else ""


def recording_spellings(entry, kana):
    """Use dictionary orthography only for the same token and spoken form."""
    from .japanese import _dictionary
    from sudachipy import SplitMode
    tokens = _dictionary().tokenizer(mode=SplitMode.B).tokenize(entry.word)
    if len(tokens) == 1:
        token = tokens[0]
        if not token.is_oov() and token.reading_form() == kana and (
                not entry.pos or entry.pos == token.part_of_speech()[0]):
            spelling = token.normalized_form()
            if spelling != entry.word:
                yield spelling


@lru_cache(maxsize=1)
def engines(folder):
    import os
    import sys
    root = folder / "pyopenjtalk"
    with os.add_dll_directory(str(folder / "pyopenjtalk_plus.libs")):
        sys.path.insert(0, str(folder))
        try:
            from pyopenjtalk import openjtalk, htsengine
        finally:
            sys.path.remove(str(folder))
    return (openjtalk.OpenJTalk(str(root / "dictionary").encode()),
            htsengine.HTSEngine(str(root / "htsvoice/mei_normal.htsvoice").encode()))


def synthesize(folder, word, kana, speed):
    import numpy as np
    front, voice = engines(folder)
    # Use lexical pitch only if the isolated word agrees with the caption reading.
    rows = front.run_mecab(word) if len(word) <= 64 else []
    fields = rows[0].split(",") if len(rows) == 1 else []
    accent, pron = 0, kana
    count = sum(ch not in "ァィゥェォャュョヮ" for ch in kana)
    if not count or kana[0] in "ァィゥェォャュョヮーッ":
        raise ValueError("No playable reading for this word.")
    if len(fields) >= 11 and fields[8] == kana and re.fullmatch("[ァ-ヴー]+", fields[9]):
        pitch, _, length = fields[10].partition("/")
        if pitch.isdecimal() and length == str(count) and int(pitch) <= count:
            accent, pron = int(pitch), fields[9]
    feature = dict(string=kana, pos="名詞", pos_group1="一般", pos_group2="*", pos_group3="*",
                   ctype="*", cform="*", orig=kana, read=kana, pron=pron, acc=accent,
                   mora_size=count, chain_rule="*", chain_flag=-1)
    labels = front.make_label([feature])
    if len(labels) < 3:
        raise ValueError("No playable reading for this word.")
    voice.set_speed(speed)
    audio = voice.synthesize(labels).astype(np.float32)
    peak = float(np.max(np.abs(audio), initial=0))
    if not peak:
        raise ValueError("Voice returned no sound.")
    audio *= .78 / peak
    edges = np.flatnonzero(np.abs(audio) > .002)
    rate = voice.get_sampling_frequency()
    return audio[max(0, edges[0]-rate//20):edges[-1]+rate//9], rate
