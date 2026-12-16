import unittest

from app.audio.monitor import DelayLine
from app.ui.caption_model import CaptionModel


class TimelineTests(unittest.TestCase):
    def test_sync_hold_and_recovery(self):
        line = DelayLine(9000, True)
        for i in range(475):
            line.push(i)
            line.pull()
        pos = line.snapshot()
        self.assertEqual((pos.state, pos.target, pos.delay), ("syncing", 9, 9.5))
        line.ready_until = 12
        for i in range(475, 625):
            line.push(i)
            line.pull()
        pos = line.snapshot()
        self.assertEqual((pos.state, pos.played, pos.delay), ("playing", 3, 9.5))

    def test_output_latency_affects_captions_only(self):
        for synchronized in (False, True):
            line = DelayLine(2000, synchronized)
            line.output_latency = .05
            self.assertAlmostEqual(line.caption_deadline(1, 3, 300), .75 if synchronized else 2.75)
            self.assertEqual(line.snapshot().delay, 0)

    def test_zero_buffer_underrun(self):
        line = DelayLine(0)
        line.push(1)
        line.pull()
        self.assertEqual(line.snapshot().fill, 1)
        line.pull()
        self.assertEqual(line.snapshot().state, "refilling")
        line.push(2)
        line.pull()
        self.assertEqual(line.snapshot().state, "playing")

    def test_bounded_caption_spans(self):
        model = CaptionModel(2)
        for i in range(5):
            model.add_final(str(i), i, i + 1)
        self.assertEqual(model.spans, {4: (3, 4), 5: (4, 5)})
        model.clear()
        self.assertFalse(model.spans)

    def test_pause_resume_rewind_and_normal(self):
        from app.audio.monitor import SILENCE
        line = DelayLine(500, history_seconds=30)
        def step(n):
            line.push(n)
            return line.pull()
        for n in range(625):
            step(n)
        line.control("pause")
        for n in range(625, 725):
            self.assertEqual(step(n), SILENCE)
        self.assertEqual(line.playhead, 600)
        self.assertEqual(line.snapshot().state, "paused")
        line.control("pause")
        self.assertEqual(step(725), 600)
        line.control("jump", -10)
        self.assertEqual(step(726), 101)
        line.control("jump", 10)
        self.assertEqual(step(727), 602)
        line.control("sentence", 2)
        self.assertEqual(step(728), 100)
        line.control("normal")
        self.assertEqual(step(729), 704)
        self.assertAlmostEqual(line.snapshot().delay, .5)

    def test_expired_pause_stays_silent(self):
        from app.audio.monitor import SILENCE
        line = DelayLine(0, history_seconds=30)
        line.push(0)
        line.pull()
        line.control("pause")
        for n in range(1, 6001):
            line.push(n)
            self.assertEqual(line.pull(), SILENCE)
        self.assertTrue(line.expired)
        self.assertEqual(len(line.history), 1501)
        line.control("pause")
        line.push(6001)
        self.assertEqual(line.pull(), 4502)
        self.assertFalse(line.expired)

    def test_review_never_mutates_history(self):
        model = CaptionModel()
        model.add_final("one", 1, 2)
        model.add_final("two", 2, 3)
        model.set_partial("three", "")
        model.review(1)
        self.assertEqual(model.last_lines(2), (["one"], ""))
        model.review(None)
        self.assertEqual(model.last_lines(3), (["one", "two"], "three"))
        self.assertEqual(model.final_count, 2)
