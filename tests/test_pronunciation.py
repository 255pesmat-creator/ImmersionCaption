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
