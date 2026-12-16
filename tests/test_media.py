"""No playback hardware required."""
import unittest
from unittest.mock import Mock

import numpy as np

from app.audio.media import MediaSource
from app.asr.streaming import CaptionEvent
from app.core.controller import CaptionController


class MediaTests(unittest.TestCase):
    def test_seek_isolates_queued_and_inflight_audio(self):
        capture = MediaSource()
        old = capture.segment
        capture.push(np.ones(16000, np.float32))
        capture.seek(31.5)
        self.assertFalse(old.valid)
        self.assertEqual(old.output.samples, 0)
        self.assertEqual(capture.segment.offset, 31.5)
        receiver = Mock()
        event = CaptionEvent("final", text="example", start=31.5, end=32.)
        CaptionController._media_caption(receiver, old, event, {"text": "old"})
        receiver._schedule.assert_not_called()
        CaptionController._media_caption(receiver, capture.segment, event, {"text": "new"})
        receiver._schedule.assert_called_once_with(capture.segment, 31.5, event, {"text": "new"})

    def test_buffer_waits_for_finalized_audio_and_recovers(self):
        segment = MediaSource().segment
        segment.progress(9., 0., False)
        self.assertFalse(segment.playable(0., 9))
        segment.progress(10., 3., False)
        self.assertTrue(segment.playable(0., 9))
        self.assertFalse(segment.playable(2.9, 9))
        segment.progress(12., 7., False)
        self.assertTrue(segment.playable(2.9, 9))
        segment.progress(12., 7., True)
        self.assertTrue(segment.playable(11.99, 9))

    def test_no_early_captions_or_duplicates(self):
        from collections import deque
        receiver = Mock()
        receiver._scheduled = deque()
        receiver._present.side_effect = lambda: CaptionController._present(receiver)
        line = MediaSource().segment
        ev = CaptionEvent("final", text="movie", start=2., end=4.)
        CaptionController._schedule(receiver, line, ev.start, ev, {"text": "Film"})
        receiver._on_final.assert_not_called()
        line.paused = False
        line.caption_position = 1.9
        receiver._present()
        receiver._on_final.assert_not_called()
        line.caption_position = 2.
        receiver._present()
        receiver._present()
        receiver._on_final.assert_called_once_with("movie", 2., 4.)
        receiver.stagePhrase.emit.assert_called_once_with({"text": "Film"})

    def test_end_and_stop_ignore_late_samples(self):
        capture = MediaSource()
        chunk = np.zeros(100, np.float32)
        capture.push(chunk)
        capture.segment.ended = True
        capture.push(chunk)
        self.assertEqual(capture.segment.output.samples, 100)
        capture.stop()
        capture.push(chunk)
        self.assertEqual(capture.segment.output.samples, 0)
