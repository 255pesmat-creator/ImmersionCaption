import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import saved
from app.immersion.contracts import Definition
from browser_overlay.model import Captions


class AudioBounds(unittest.TestCase):
    def setUp(self):
        self.entry = Definition("駅", (), ("station",), language="ja", lemma="駅", start=0, end=1)
        self.first = b"AB"*6400
        self.second = b"CD"*4800
        self.phrase = self.first + bytes(9600) + self.second
        self.pcm = bytes(6400) + self.phrase + bytes(28800)
        self.text = "駅です"

    def test_shared_capture(self):
        results = []
        for path in ("desktop", "inline", "pending"):
            with tempfile.TemporaryDirectory() as folder, patch.object(saved, "local_data_dir", return_value=Path(folder)):
                model = Captions([dict(track=0, start=0, end=2100, text=self.text,
                                       segments=[(0, "駅"), (900, "です")])])
                model.definition = lambda *args: self.entry
                if path == "desktop":
                    example = saved.Example(self.text, "ja", "", self.pcm)
                    example = saved.timed_example(example, model.pack, [(0, .9, "駅"), (.9, 2.1, "です")])
                    saved.save(example, self.entry)
                elif path == "inline":
                    model.save_record(0, 55, 0, self.pcm)
                else:
                    _, uid = model.save_record(0, 55, 0)
                    model.save_record(0, 55, 0, self.pcm, uid)
                key = saved.items()[0]["id"]
                results.append((saved.clip(key), saved.word_clip(key)))
        self.assertTrue(all(pair == results[0] for pair in results))
        sentence, word = results[0]
        self.assertTrue(self.phrase in sentence and len(sentence) <= len(self.phrase)+3200)
        self.assertTrue(self.first in word and len(word) <= len(self.first)+3200)

    def test_partial_alignment_does_not_drop_other_words(self):
        ex = saved.Example(self.text, "ja", "", self.pcm, ((10.9, 11.2, 1, 3),), 10.)
        sentence, word = saved.extract_clips(ex, self.entry)
        self.assertTrue(self.phrase in sentence)
        self.assertFalse(word)

    def test_measured_origin_and_quiet_consonant(self):
        quiet = b"\x10\x00"*1800
        pcm = bytes(6400) + quiet + self.first + bytes(6400)
        ex = saved.Example("駅", "ja", "", pcm, ((12.2, 12.7125, 0, 1),), 12.)
        for clip in saved.extract_clips(ex, self.entry):
            self.assertTrue(quiet+self.first in clip)
