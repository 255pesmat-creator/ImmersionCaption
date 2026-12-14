from unittest import TestCase
from unittest.mock import MagicMock
from app.audio.monitor import DelayLine, Route, SILENCE, endpoints


class DelayTests(TestCase):
    def test_exact_delay_and_channel_integrity(self):
        for ms in (0, 500, 2000, 5000):
            line = DelayLine(ms)
            depth = ms // 20
            for n in range(600):
                line.push((n, -n))
                self.assertEqual(line.pull(), SILENCE if n < depth else (n-depth, depth-n))
            self.assertEqual(line.skipped + line.underruns, 0)
            self.assertEqual(line.playhead, 600-depth)

    def test_sync_holds_keep_packets(self):
        route = Route("Headphones", synchronized=True)
        self.assertEqual(route.delay_ms, 9000)
        for wait in (0, 10, 100):
            line = DelayLine(route.delay_ms, True)
            line.ready_until = 1.
            for n in range(500 + wait):
                line.push(n)
                self.assertEqual(line.pull(), n - 450 if 450 <= n < 500 else SILENCE)
            if wait < 100:
                line.ready_until = 7.
            for n in range(500 + wait, 750 + wait):
                line.push(n)
                self.assertEqual(line.pull(), n - 450 - wait)
            self.assertEqual(line.skipped, 0)

    def test_bounded_when_devices_stall(self):
        line = DelayLine(500)
        for _ in range(1000):
            line.push(b"test")
        self.assertLessEqual(len(line.queue), 37)
        for _ in range(50):
            line.pull()
        self.assertGreater(line.skipped, 0)
        self.assertEqual(line.pull(), SILENCE)
        self.assertGreater(line.underruns, 0)

    def test_reject_feedback_routes(self):
        for name in ("", "CABLE Input (VB-Audio Virtual Cable)", "CABLE In 16ch (VB-Audio Virtual Cable)"):
            with self.assertRaises(ValueError):
                Route(name)
        with self.assertRaises(ValueError):
            Route("Speakers", -500)

    def test_no_microphone_fallback(self):
        api = MagicMock()
        api.get_host_api_info_by_type.return_value = dict(index=1, defaultOutputDevice=2)
        api.get_device_info_generator.return_value = [
            dict(hostApi=1, index=i, name=name, maxInputChannels=2, maxOutputChannels=2, defaultSampleRate=48000)
            for i, name in enumerate(["Blue Snowball", "CABLE Input", "Headphones"])]
        inputs, outputs = endpoints(api)
        self.assertFalse(inputs)
        self.assertEqual(outputs[0]["name"], "Headphones")
        self.assertFalse(any("CABLE" in d["name"] for d in outputs))
