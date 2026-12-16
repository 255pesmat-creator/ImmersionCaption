import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
import wave

from app.audio import pronunciation as audio
from app.immersion.contracts import Definition
from app.immersion.packs.ja import pronunciation as ja


class PronunciationTests(unittest.TestCase):
    def setUp(self):
        self.entry = Definition("映画", (("Katakana", "エイガ"),), (), language="ja")

    def test_reading(self):
        self.assertEqual(ja.reading(self.entry), "エイガ")
        self.assertEqual(ja.reading(Definition("は", (), (), pos="助詞")), "ワ")
        self.assertFalse(ja.reading(Definition("?", (), ())))

    def test_spelling_alias_preserves_reading(self):
        entry = Definition("ありがとう", (("Katakana", "アリガトウ"),), (), language="ja")
        self.assertIn("有り難う", list(ja.recording_spellings(entry, "アリガトウ")))
        self.assertEqual(list(ja.recording_spellings(entry, "アリガト")), [])

    def test_opus_lookup_and_fallback_reason(self):
        import io
        import sqlite3
        import soundfile
        import numpy as np
        from contextlib import closing
        buf = io.BytesIO()
        soundfile.write(buf, np.sin(np.arange(6000)*.1), 24000, format="OGG", subtype="OPUS")
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with closing(sqlite3.connect(folder / "recordings.sqlite3")) as db:
                db.execute("PRAGMA user_version=2")
                db.execute("CREATE TABLE clips(word,reading,audio)")
                db.execute("INSERT INTO clips VALUES(?,?,?)", ("有り難う","アリガトウ",buf.getvalue()))
                db.commit()
            reasons = []
            clip, rate = audio.library_clip(folder, "ありがとう", "アリガトウ", ["有り難う"], reasons)
            self.assertGreater(len(clip), 1000)
            self.assertFalse(reasons)
            self.assertIsNone(audio.library_clip(folder, "有り難う", "アリガト", reasons=reasons))
            self.assertIn("differs", reasons[-1])
            self.assertIsNone(audio.library_clip(folder, "です", "デス", reasons=reasons))
            self.assertIn("No native clip", reasons[-1])

    def test_no_voice(self):
        with patch.object(audio, "component_folder", return_value=None):
            with self.assertRaisesRegex(ValueError, "Settings"):
                audio.sample(ja, self.entry, {"recordings": False})

    def test_recording(self):
        with TemporaryDirectory() as tmp, patch.object(audio, "local_data_dir", return_value=Path(tmp)):
            path = audio.recording_path("ja", "映画", "エイガ")
            self.assertIsNone(audio.recording_path("ja", "../test", "テスト"))
            path.parent.mkdir(parents=True)
            with wave.open(str(path), "wb") as w:
                w.setparams((1, 2, 24000, 0, "NONE", ""))
                w.writeframes(bytes([0,64])*100)
            samples, rate = audio.sample(ja, self.entry, {})
            self.assertEqual(rate, 24000)
            self.assertAlmostEqual(samples[0], .5)

    def test_route(self):
        api = Mock()
        api.get_host_api_info_by_type.return_value = dict(index=2, defaultOutputDevice=0)
        api.get_device_info_generator.return_value = [
            dict(index=i, hostApi=2, name=name, maxOutputChannels=2)
            for i, name in enumerate(("CABLE Input", "Headphones"))]
        self.assertEqual(audio.output_device(api, "Headphones")["index"], 1)
        for target in ("", "Unplugged", "CABLE Input"):
            with self.assertRaises(ValueError):
                audio.output_device(api, target)

    def test_repeat(self):
        provider = Mock()
        provider.reading.return_value = "エイガ"
        with patch.object(audio, "component_folder", return_value=Path("voice")):
            for slow in (True, True, False):
                audio.sample(provider, self.entry, dict(slow=slow, recordings=False))
        self.assertEqual(provider.synthesize.call_count, 2)

    def test_native_priority_and_exact_reading(self):
        import sqlite3
        with TemporaryDirectory() as temp:
            root = Path(temp)
            db = sqlite3.connect(root / "recordings.sqlite3")
            db.execute("PRAGMA user_version=1")
            db.execute("CREATE TABLE clips(word,reading,audio)")
            db.execute("INSERT INTO clips VALUES(?,?,?)", ("映画","エイガ",bytes([17, 51])*80))
            db.commit()
            db.close()
            provider = Mock()
            provider.component = "voice"
            provider.reading.return_value = "エイガ"
            with patch.object(audio, "component_folder", return_value=root), patch.object(audio, "local_data_dir", return_value=root):
                (samples, rate), source = audio.resolve_sample(provider, self.entry, {})
                self.assertEqual((len(samples), rate, source), (320,24000,"Native"))
                provider.synthesize.assert_not_called()
                self.assertEqual(audio.resolve_sample(provider, self.entry, {"native":False})[1],"Synthesized")
                provider.reading.return_value = "エーガ"
                self.assertEqual(audio.resolve_sample(provider, self.entry, {})[1],"Synthesized")
                provider.reading.return_value = "エイガ"
                path = audio.recording_path("ja", "映画", "エイガ")
                path.parent.mkdir(parents=True)
                with wave.open(str(path), "wb") as wav:
                    wav.setparams((1, 2, 16000, 0, "NONE", ""))
                    wav.writeframes(bytes([0, 32])*100)
                self.assertEqual(audio.resolve_sample(provider, self.entry, {})[1],"Personal")
                self.assertEqual(audio.resolve_sample(provider, self.entry, {"recordings":False})[1],"Native")
                path.write_bytes(b"bad")
                self.assertEqual(audio.resolve_sample(provider, self.entry, {})[1],"Native")

    def test_broken_library_falls_back(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "recordings.sqlite3").write_bytes(b"incomplete")
            with patch.object(audio, "component_folder", return_value=folder), patch.object(audio,"generated",return_value=([],48000)):
                self.assertEqual(audio.resolve_sample(ja,self.entry,{"recordings":False})[1],"Synthesized")
