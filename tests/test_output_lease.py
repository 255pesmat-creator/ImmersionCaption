import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app.audio.output_lease import _apply, _restore, recover


class Devices:
    def __init__(self):
        self.outputs = ["speakers", "headphones", "calls"]

    def cable(self):
        return "cable"

    def current(self, role):
        return self.outputs[role]

    def select(self, role, device):
        self.outputs[role] = device


class RestoreTests(TestCase):
    def setUp(self):
        self.api = Devices()
        self.state = dict(before=self.api.outputs[:2], cable="cable", token="test", owners=[])

    def test_distinct_playback_roles(self):
        _apply(self.api, self.state)
        self.assertEqual(self.api.outputs, ["cable", "cable", "calls"])
        _restore(self.api, self.state)
        self.assertEqual(self.api.outputs, ["speakers", "headphones", "calls"])

    def test_manual_change_is_preserved(self):
        _apply(self.api, self.state)
        self.api.outputs[1] = "new device"
        _restore(self.api, self.state)
        self.assertEqual(self.api.outputs, ["speakers", "new device", "calls"])

    def test_interrupted_transition(self):
        self.api.outputs[1] = "different"
        with self.assertRaises(RuntimeError):
            _apply(self.api, self.state)
        _restore(self.api, self.state)
        self.assertEqual(self.api.outputs, ["speakers", "different", "calls"])

    def test_next_launch_after_entire_process_tree_exits(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "restore.json"
            path.write_text(json.dumps(self.state))
            _apply(self.api, self.state)
            with patch("app.audio.output_lease._journal", return_value=path), \
                    patch("app.audio.output_lease.Playback", return_value=self.api):
                recover()
                recover()
            self.assertFalse(path.exists())
            self.assertEqual(self.api.outputs, ["speakers", "headphones", "calls"])
