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


class SubtitleTimingTests(unittest.TestCase):
    def test_trim_and_pause_with_repeated_words(self):
        import numpy as np
        from app.core.subtitle_timing import estimate
        x = np.zeros(32000, dtype="<i2")
        x[3200:9600] = 5000
        x[16000:24000] = 6000
        x[30000] = 32000
        words = estimate("Go, go!", x.tobytes(), 2)
        spans = align("Go, go!", words, 10, 12)
        self.assertEqual([s[2:] for s in spans], [(0,2), (4,6)])
        for span, expected in zip(spans, [(10.2,10.6), (11,11.5)]):
            for actual, target in zip(span, expected):
                self.assertAlmostEqual(actual, target, delta=.04)

    def test_truncated_clip_after_seek_does_not_shift_words(self):
        from app.core.subtitle_timing import estimate
        clip = bytes(16000) + b"\\x00\\x10"*8000
        self.assertEqual(estimate("Go go", clip, 2), ((0.,1.,"Go"), (1.,2.,"go")))
        self.assertEqual(estimate("Go go", b"", 2), estimate("Go go", bytes(64000), 2))
        self.assertFalse(estimate("...", b"", 2))

    def test_pack_weights_and_old_pack_fallback(self):
        from app.core.subtitle_timing import estimate
        from app.immersion.languages import MODULES
        ja = MODULES["ja"]
        self.assertEqual(ja.timing_weights("学校、駅"), ((0,2,4),(3,4,2)))
        self.assertEqual(ja.timing_weights("今日")[0][2], 2)
        self.assertEqual(estimate("今日、学校", b"", 3, ja), ((0.,1.,"今日"), (1.,3.,"学校")))
        old = SimpleNamespace(hover_words=lambda _: ((0,1),(2,4)))
        self.assertEqual(estimate("駅、先生", b"", 3, old), ((0.,1.,"駅"), (1.,3.,"先生")))

    def test_noisy_pcm_is_ordered_and_bounded(self):
        import numpy as np
        from app.core.subtitle_timing import estimate
        rng = np.random.default_rng(157)
        for frames in range(12, 350, 7):
            levels = rng.choice([0, 100, 2000], size=frames)
            pcm = np.repeat(levels, 160).astype("<i2").tobytes()
            last = 0.
            for start, end, _ in estimate("a longer sentence with several words", pcm, frames/100):
                self.assertGreaterEqual(start, last-1e-9)
                self.assertGreater(end, start)
                self.assertLessEqual(end, frames/100)
                last = end
