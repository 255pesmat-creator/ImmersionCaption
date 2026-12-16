import unittest
from types import SimpleNamespace

from app.core.word_timing import align


class WordTimingTests(unittest.TestCase):
    def test_pack_joins_characters_and_splits_phrases(self):
        pack = SimpleNamespace(hover_words=lambda _: ((0, 2), (2, 3), (4, 6)))
        times = align("学校へ、行く。", [(0, .25, " 学"), (.25, .75, "校へ、"),
                                  (1, 2, "行く。")], 11, 12.5, pack)
        self.assertEqual(times, ((11, 11.5, 0, 2), (11.5, 11.75, 2, 3), (12, 12.5, 4, 6)))

    def test_repeated_words_and_pause(self):
        times = align("Go, go!", [(0, .2, " Go,"), (.6, 1, " go!")], 0, 1)
        self.assertEqual(times, ((0, .2, 0, 2), (.6, 1, 4, 6)))

    def test_no_timing_for_unmatched_or_missing_audio(self):
        self.assertFalse(align("hello", [(0, .2, "unknown"), (.5, .5, "hello")], 0, 1))
