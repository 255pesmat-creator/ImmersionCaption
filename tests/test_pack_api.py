"""Test the language-independent boundary and the reference pack."""
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

from app.immersion import packs
from app.immersion.languages import MODULES, discover
from app.immersion.contracts import Pick
from app.immersion.packs.ja.japanese import segment
from app.immersion.packs.ja.mix import _render
from app.ui.workspace import source_target


class PackTests(unittest.TestCase):
    def test_optional_pack(self):
        with TemporaryDirectory() as folder, patch.object(packs, "__path__", [folder]):
            self.assertEqual(discover(), {})
            fake = Path(folder) / "demo"
            fake.mkdir()
            (fake/"pack.json").write_text('{"code":"demo","api":99}')
            with self.assertLogs("app.immersion.languages", "ERROR"):
                self.assertEqual(discover(), {})

    def test_dictionary(self):
        ja = MODULES["ja"]
        word = ja.lookup("駅で食べました。", 2)
        self.assertEqual(word.lemma, "食べる")
        self.assertEqual([x[1] for x in word.pronunciations], ["たべ", "タベ", "tabe"])
        self.assertEqual(ja.lookup("駅で食べました。", 1).pos, "助詞")
        self.assertIsNone(ja.lookup("駅。", 1))

    def test_romaji(self):
        from app.immersion.packs.ja.romaji import romanize
        for kana, expected in (("えき", "eki"), ("しんよう", "shin'you"), ("まっちゃ", "matcha"),
                               ("とうきょう", "toukyou"), ("がっこう", "gakkou"), ("こーひー", "koohii")):
            self.assertEqual(romanize(kana), expected)

    def test_original_offsets(self):
        text = "駅で映画を見た"
        tokens = segment(text)
        first, second = Pick(tokens[0], "station", 0), Pick(tokens[2], "movie", 0)
        line = _render(text, [first, second])
        self.assertEqual(source_target(line, 4), (text, 0, first))
        self.assertEqual(source_target(line, line.index("で")), (text, 1, None))
        self.assertEqual(source_target(line, line.index("を")), (text, 4, None))
