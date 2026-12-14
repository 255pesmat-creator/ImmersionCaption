import importlib.util
import unittest

from app.immersion.packs.ja.japanese import segment


class EmptyCaptionTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(segment(""), [])


@unittest.skipUnless(importlib.util.find_spec("sudachipy") and importlib.util.find_spec("sudachidict_small"),
                     "optional Japanese dependencies missing")
class SegmentationTests(unittest.TestCase):
    def test_lookup_forms(self):
        words = {t.surface: t.lemma for t in segment("昨日は友達と映画を見に行きました。") if t.candidate}
        self.assertEqual(words, {"昨日": "昨日", "友達": "友達", "映画": "映画", "見": "見る", "行き": "行く"})

    def test_original_offsets(self):
        for line in ["🙂  映画を見た。映画！", "BraveでＡＢＣを見ます。", "今日はいい天気ですね。", "   "]:
            with self.subTest(line=line):
                cursor = 0
                for t in segment(line):
                    self.assertEqual(t.start, cursor)
                    self.assertEqual(t.surface, line[t.start:t.end])
                    cursor = t.end
                self.assertEqual(cursor, len(line))

    def test_reading_and_inflection(self):
        verb = segment("食べました。")[0]
        self.assertEqual((verb.surface, verb.lemma, verb.reading), ("食べ", "食べる", "タベ"))

    def test_exclude_numbers_names_and_symbols(self):
        self.assertFalse(any(t.candidate for t in segment("東京、123！🙂")))
