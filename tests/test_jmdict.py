from dataclasses import replace
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app.immersion.packs.ja.japanese import Token
from app.immersion.packs.ja.jmdict import Lexicon, build, install


DATA = """<JMdict><entry>
<k_ele><keb>甲</keb></k_ele><k_ele><keb>乙</keb></k_ele>
<r_ele><reb>こう</reb><re_restr>甲</re_restr></r_ele>
<r_ele><reb>おつ</reb><re_restr>乙</re_restr></r_ele>
<sense><pos>noun</pos><gloss>shared</gloss></sense>
<sense><stagk>甲</stagk><gloss>first</gloss></sense>
<sense><stagr>おつ</stagr><gloss>second</gloss></sense>
</entry><entry><r_ele><reb>たべる</reb></r_ele>
<sense><pos>Ichidan verb</pos><gloss>to eat</gloss></sense>
</entry></JMdict>"""


def noun(word):
    return Token(0, len(word), word, word, "", "名詞", "普通名詞", False)


class DictionaryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        self.source = self.path.with_suffix(".gz")
        self.source.write_bytes(gzip.compress(DATA.encode()))

    def test_missing_optional_data(self):
        with Lexicon(self.path) as lex:
            self.assertEqual(lex.analyze("映画"), [])
        self.assertFalse(self.path.exists())

    def test_restrictions_and_alternatives(self):
        self.assertEqual(build(self.source, self.path), 2)
        with Lexicon(self.path) as lex:
            for word in ("甲", "こう"):
                self.assertEqual(lex.lookup(noun(word)), ["shared", "first"])
            for word in ("乙", "おつ"):
                self.assertEqual(lex.lookup(noun(word)), ["shared", "second"])
            self.assertEqual(lex.lookup(noun("missing")), [])

    def test_inflection_and_particles(self):
        build(self.source, self.path)
        verb = Token(0, 2, "たべ", "たべる", "タベ", "動詞", "一般", False)
        particle = Token(2, 3, "は", "は", "ハ", "助詞", "係助詞", False)
        with patch("app.immersion.packs.ja.jmdict.segment", return_value=[verb, particle]):
            with Lexicon(self.path) as lex:
                self.assertEqual(lex.analyze("たべは"), [(replace(verb, common=False), ["to eat"])])

    def test_longest_compound_and_priority(self):
        entries = "".join(f"<entry><k_ele><keb>{word}</keb>{priority}</k_ele>"
                          f"<r_ele><reb>{reading}</reb></r_ele><sense><pos>noun</pos>"
                          f"<gloss>{meaning}</gloss></sense></entry>"
                          for word, reading, meaning, priority in [
                              ("自動", "じどう", "automatic", ""),
                              ("自動販売機", "じどうはんばいき", "vending machine", "<ke_pri>ichi1</ke_pri>"),
                              ("交差点", "こうさてん", "intersection", "")])
        self.source.write_bytes(gzip.compress(("<JMdict>"+entries+"</JMdict>").encode()))
        build(self.source, self.path)
        with Lexicon(self.path) as lex:
            entries = lex.analyze("交差点の自動販売機")
        self.assertEqual([(t.start, t.end, t.common, gloss[0]) for t, gloss in entries],
                         [(0,3,False,"intersection"), (4,9,True,"vending machine")])

    def test_short_download_preserves_index(self):
        build(self.source, self.path)
        before = self.path.read_bytes()
        with patch("app.immersion.packs.ja.jmdict.index_path", return_value=self.path), \
                patch("urllib.request.urlopen", return_value=self.source.open("rb")):
            with self.assertRaises(ValueError):
                install()
        self.assertEqual(self.path.read_bytes(), before)
