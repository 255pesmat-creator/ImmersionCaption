"""The word-alignment pass must never decode a silent tail as a new utterance."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import numpy as np

from app.asr.filters import HallucinationFilter
from app.asr.faster_whisper_backend import FasterWhisperBackend


def segment(text):
    words = [SimpleNamespace(word=c, start=i/10, end=(i+1)/10) for i,c in enumerate(text)]
    return SimpleNamespace(text=text, start=0., end=len(text)/10, words=words,
                           no_speech_prob=0., avg_logprob=-.1, compression_ratio=1.)


class TimedDecodeTests(unittest.TestCase):
    def setUp(self):
        self.backend = FasterWhisperBackend()
        self.backend.model = Mock()
        self.backend.word_timestamps = True
        self.info = SimpleNamespace(language='ja', language_probability=1.)

    def decode(self, segments, seconds=7, final=True, translate=False):
        self.backend.model.transcribe.return_value = (segments, self.info)
        return self.backend.transcribe(np.zeros(16000*seconds, dtype='f'), 'ja', None, final, translate)

    def test_does_not_resume_after_timed_window(self):
        def stream():
            yield segment('学校です。今日は晴れ。')
            self.fail('advanced into trailing silence')
        result = self.decode(stream())
        self.assertEqual(result.text, '学校です。今日は晴れ。')
        self.assertEqual(''.join(s for _,_,s in result.words),result.text)
        self.assertTrue(self.backend.model.transcribe.call_args.kwargs['word_timestamps'])

    def test_real_closing_phrase_is_kept(self):
        text='ご視聴ありがとうございました。'
        tr = self.decode([segment(text)])
        self.assertEqual(tr.text,text)
        self.assertEqual(HallucinationFilter().clean(tr, 2.2, True), text)
        self.assertEqual(HallucinationFilter().clean(tr, .7, True), "")
        tr.no_speech_prob = .7
        self.assertEqual(HallucinationFilter().clean(tr, 2.2, True), "")

    def test_empty_timed_result(self):
        self.assertEqual(self.decode(iter([])).text,'')

    def test_long_inputs_and_untimed_paths_keep_multiple_segments(self):
        for args in (dict(seconds=31),dict(final=False),dict(translate=True)):
            result = self.decode([segment('映画'),segment('学校')],**args)
            self.assertEqual(result.text,'映画学校')
        self.backend.word_timestamps = False
        self.assertEqual(self.decode([segment('駅'),segment('です')]).text,'駅です')

