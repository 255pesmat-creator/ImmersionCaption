"""Offline Japanese segmentation. Preview with python -m app.immersion.packs.ja.japanese TEXT."""

from dataclasses import dataclass
from functools import lru_cache


from app.immersion.contracts import Definition, Entry, Token as BaseToken


@dataclass(frozen=True, slots=True)
class Token(BaseToken):
    common: bool | None = None
    assisted: bool = False

    @property
    def candidate(self) -> bool:
        """First-pass vocabulary filter, before English dictionary lookup."""
        return not self.unknown and (
            (self.pos == "名詞" and self.subtype == "普通名詞")
            or self.pos in {"動詞", "形容詞", "形状詞", "副詞"}
        )


@lru_cache(maxsize=1)
def _dictionary():
    try:
        from sudachipy import Dictionary
        import sudachidict_small  # Ensure the optional dictionary is installed.
    except ImportError as exc:
        raise RuntimeError("Install Japanese support with python -m pip install -r requirements-ja.txt") from exc
    return Dictionary(dict="small")


def segment(text: str) -> list[Token]:
    """Share the dictionary, but keep mutable tokenizer state local to each call."""
    if not text:
        return []
    dictionary = _dictionary()
    from sudachipy import SplitMode

    tokens = []
    for word in dictionary.tokenizer(mode=SplitMode.B).tokenize(text):
        start, end = word.begin(), word.end()
        pos, subtype = word.part_of_speech()[:2]
        tokens.append(Token(start, end, text[start:end], word.dictionary_form(),
                            word.reading_form(), pos, subtype, word.is_oov()))
    # Sudachi can split 何分 or read it as なにぶん even before a duration verb.
    if "何分" in text:
        for i in reversed(range(len(tokens))):
            t = tokens[i]
            if t.surface in {"何", "何分"} and text.startswith(("何分かか", "何分掛か"), t.start):
                stop = i + (2 if t.surface == "何" else 1)
                if stop <= len(tokens) and tokens[stop-1].end == t.start + 2:
                    tokens[i:stop] = [Token(t.start, t.start+2, "何分", "何分", "ナンプン", "名詞", "普通名詞", False)]
    return tokens


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Preview Japanese caption segmentation offline.")
    parser.add_argument("text", nargs="?", default="昨日は友達と映画を見に行きました。")
    for token in segment(parser.parse_args().text):
        print("*" if token.candidate else " ", token.surface, token.lemma, token.reading, token.pos, sep="\t")


class Japanese:
    from . import pronunciation
    from .furigana import OPTIONS as caption_readings
    reading_glyph = "あ"
    reading_tip = "Show pronunciation guides above kanji in Japanese captions."

    @staticmethod
    def annotate(text, script):
        from .furigana import annotate
        return annotate(text, script)

    @staticmethod
    @lru_cache(maxsize=64)
    def hover_words(text):
        return tuple((t.start, t.end) for t in segment(text)
                     if t.pos not in {"補助記号", "記号", "空白"})

    @staticmethod
    @lru_cache(maxsize=64)
    def timing_weights(text):
        """Approximate mora counts. Small combining kana share the previous beat."""
        return tuple((t.start, t.end, max(1, sum(c not in "ャュョァィゥェォヮ"
                                                   for c in (t.reading or t.surface))))
                     for t in segment(text) if t.pos not in {"補助記号", "記号", "空白"})

    @staticmethod
    def word_key(token):
        return token.lemma or token.surface

    @staticmethod
    def annotated_words(text, script):
        from .furigana import annotate
        return annotate(text, script, keyed=True)

    code = "ja"
    name = "Japanese"
    vocabulary_choices = ("All vocabulary", "Common words only", "Skip common words")
    vocabulary_help = ("Uses the dictionary’s priority flags as a rough difficulty guide. "
                       "Expressions without frequency information remain available.")

    def filter_entries(self, entries, choice):
        if choice not in self.vocabulary_choices[1:]:
            return entries
        common = choice == self.vocabulary_choices[1]
        return [entry for entry in entries if getattr(entry[0], "common", None) in (common, None)]

    reading_defaults = {"Hiragana": True, "Katakana": True, "Rōmaji": False}

    def matches(self, text, *, automatic):
        # Han characters alone are shared with Chinese. Use kana for text-only detection.
        import re
        return bool(re.search(r"[ぁ-ヿ]" if automatic else r"[ぁ-ヿ一-鿿]", text))

    def lookup_key(self, key):
        """A stored dictionary form may be a whole expression, not its first word."""
        entry = self.lookup(key, 0)
        if entry and entry.key == key:
            return entry
        from app.immersion.contracts import Pick
        parts = segment(key)
        pos = parts[-1].pos if parts else ""
        token = Token(0, len(key), key, key, "", pos, "慣用句", False)
        return self.lookup(key, 0, Pick(token, "", 0))

    def lookup(self, text, offset, pick=None):
        return self.lookup_context(text, offset, pick, "")

    def lookup_context(self, text, offset, pick, translation):
        from .context import contextual_gloss, rank_senses
        from .jmdict import KANA, Lexicon
        with Lexicon() as lex:
            token = pick.token if pick else lex.word_at(text, offset)
            if not token or token.pos in {"補助記号", "記号", "空白"}:
                return None
            senses = lex.lookup(token, manual=True)
        reading = token.reading
        if not reading or (pick and token.surface != token.lemma and token.surface.endswith(token.lemma)):
            reading = "".join(t.reading for t in segment(token.surface))
        hiragana = reading.translate(KANA)
        kana = (("Hiragana", hiragana), ("Katakana", reading)) if reading and not token.unknown else ()
        if kana:
            from .romaji import romanize
            latin = {"は": "wa", "へ": "e"}.get(token.surface) if token.pos == "助詞" else None
            latin = latin or romanize(hiragana)
            if latin:
                kana += (("Rōmaji", latin),)
        hint = contextual_gloss(text, token, senses, translation) if token.candidate or pick else ""
        if hint:
            senses = rank_senses(senses, hint)
        elif pick and pick.value:
            senses = list(dict.fromkeys([pick.value, *senses]))
        return Definition(token.surface, kana, tuple(senses), token.lemma, token.pos, language=self.code,
                          key=self.word_key(token), start=token.start, end=token.end, context_gloss=hint)

    def analyze(self, text):
        from .mix import analyze
        return [Entry(token, senses) for token, senses in analyze(text, expanded=True)]

    @staticmethod
    def density_units(entries):
        return sum(not token.assisted for token, _ in entries)

    supports_priority = True

    def render(self, text, entries, density, offset, english, history, key, *, preferred=()):
        from .mix import mix, spacing
        return mix(text, entries, density, offset, english, previous=history.get(key),
                   weights=spacing(history, key, preferred), preferred=preferred)

    def carry(self, text, previous):
        from .mix import carry
        return carry(text, previous)
