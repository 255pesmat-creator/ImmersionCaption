"""Real Japanese pack, offline. Check sense choice separately from density."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from app.immersion.contracts import SourceLine
from app.immersion.languages import MODULES, lookup_word


class ContextTests(TestCase):
    ja = MODULES["ja"]

    def check_hint(self, text, word, expected, translation=""):
        start = text.index(word)
        entries = self.ja.analyze(text)
        line = self.ja.render(text, entries, 100, 0, translation, {}, 1)
        pick = next((p for p in getattr(line, "picks", ()) if p.token.start == start), None)
        self.assertEqual(pick.value if pick else "", expected)
        for target in (None, pick):
            entry = lookup_word(self.ja, text, start, target, translation=translation)
            self.assertEqual(entry.context_gloss, expected)
            if expected:
                self.assertEqual(entry.meanings[0], expected)
                self.assertEqual(text[entry.start:entry.end], word)

    def test_grammar_with_and_without_english(self):
        for text, word, expected in (
                ("いいえ、問題ない。", "問題", "problem"), ("問題に答えて。", "問題", "question"),
                ("薬を飲む", "飲む", "take"), ("水を飲む", "飲む", "drink"),
                ("荷物が重い", "重い", "heavy"), ("病気が重い", "重い", "serious"),
                ("この部屋はとても明るい", "明るい", "bright"), ("性格が明るい", "明るい", "cheerful"),
                ("家賃が高い", "高い", "expensive"), ("背が高い", "高い", "tall"),
                ("声が低い", "低い", "low-pitched"), ("本を開く", "開く", "open"),
                ("会議を開く", "開く", "hold"), ("ケーキを焼く", "焼く", "bake"),
                ("魚を焼く", "焼く", "grill"), ("間違いを直す", "直す", "correct"),
                ("自転車を直す", "直す", "repair")):
            with self.subTest(text=text):
                self.check_hint(text, word, expected)
        self.check_hint("映画を見る", "見る", "watch", "I see a movie.")
        self.check_hint("これが高い", "高い", "expensive", "This is expensive.")

    def test_paired_hints(self):
        for text, english, expected in (
                ("背が高い", "", "heightがtall"),
                ("クラブに入る", "", "clubにjoin"),
                ("クラブに入る", "I enter a nightclub.", "nightclubにenter")):
            line = self.ja.render(text, self.ja.analyze(text), 100, 0, english, {}, 1)
            self.assertEqual(line, expected)
            for pick in line.picks:
                entry = lookup_word(self.ja, text, pick.token.start, translation=english)
                self.assertEqual(entry.context_gloss, pick.value)
        self.assertEqual(self.ja.lookup("電話がかかってきた", 3).context_gloss, "come in")

    def test_weak_or_conflicting_evidence(self):
        self.check_hint("これが高い", "高い", "")
        self.check_hint("その話", "話", "")
        self.check_hint("この場所", "場所", "", "A place with space.")
        self.check_hint("これが高い。今日は晴れ。", "高い", "", "It is expensive.")
        self.check_hint("これが高い。今日は晴れ。", "高い", "", "I like it. That is expensive.")
        self.check_hint("これが高い。今日は晴れ。", "高い", "tall", "It is tall. It is sunny.")

    def test_multiple_senses_one_caption(self):
        text = "背が高いけど家賃も高い"
        entry = lookup_word(self.ja, text, text.index("高"))
        self.assertEqual(entry.context_gloss, "tall")
        entry = lookup_word(self.ja, text, text.rindex("高"), translation="Tall and expensive.")
        self.assertEqual(entry.context_gloss, "expensive")
        text = "これも高いしあれも高い"
        entry = lookup_word(self.ja, text, text.rindex("高"), translation="It is tall.")
        self.assertFalse(entry.context_gloss)

    def test_inflected_popup_keeps_all_alternatives(self):
        entry = self.ja.lookup("映画を見ました。", 3)
        self.assertEqual((entry.word,entry.key,entry.context_gloss), ("見","見る","watch"))
        self.assertTrue(any("to see" in s for s in entry.meanings))
        self.assertEqual(self.ja.lookup("電話をかけた。", 3).context_gloss, "call")
        self.assertEqual(self.ja.lookup("薬を飲んだ。", 2).context_gloss, "take")

    def test_attached_translation_and_older_packs(self):
        line = SourceLine("これを見る。", "ja")
        line.example = SimpleNamespace(translation="I saw this.")
        self.assertEqual(lookup_word(self.ja, line, 3).context_gloss, "see")
        old = SimpleNamespace(lookup=Mock(return_value=None))
        lookup_word(old, line, 3)
        old.lookup.assert_called_once_with(line, 3, None)

    def test_matched_subtitle_dialogue(self):
        from app.native_packs.english_context import dialogue
        for text, word, subtitle, expected in (
            ("これが高い", "高い", "MAN: [loud music] This costs a fortune!", "expensive"),
            ("これが高い", "高い", "She's taller.", "tall"),
            ("これが高い", "高い", "It's pricey.", "expensive"),
            ("これが重い", "重い", "This is heavier.", "heavy"),
            ("これが安い", "安い", "That's affordable.", "inexpensive"),
            ("これが高い", "高い", "[loud music]", ""),
            ("これが高い", "高い", "Tall and pricey.", ""),
            ("背が高い", "高い", "It costs too much.", "tall"),
            ("これが高い。これが高い。", "高い", "It's pricier. She's taller.", ""),
        ):
            with self.subTest(subtitle=subtitle):
                self.check_hint(text, word, expected, dialogue(subtitle))

    def test_bound_subtitle_preserves_example(self):
        from app.core.controller import AsrWorker
        from app.core.subtitles import Cue, Tracks, SubtitleSession
        from app.ui.saved import bind_lines
        subtitle = "SALLY: It's pricey."
        session = SubtitleSession(Tracks("ja", translation=(Cue(1, 3, subtitle),)), 0)
        for end, expected in ((3, "expensive"), (1.5, "")):
            phrase = {}
            AsrWorker._matched_translation(phrase, session, session.match(1, end))
            page = SimpleNamespace(modules={1:"ja"}, clips={}, timings={}, profile="ja",
                live=SimpleNamespace(captions=SimpleNamespace(spans={})),
                translations={1:phrase["text"]}, subtitle_context={1:phrase["subtitle_context"]})
            browser = SimpleNamespace(lines=["これが高い"])
            bind_lines(browser, page, 1, 1)
            line = browser.lines[0]
            self.assertEqual(line.example.translation, subtitle)
            self.assertEqual(lookup_word(self.ja, line, 3).context_gloss, expected)
        self.assertFalse(session.match(4, 5))
        self.assertEqual(session.context, "")

    def test_high_density_keeps_inflections_and_lemma_keys(self):
        text = "私は学校で勉強しています。ご飯を食べました。"
        entries = self.ja.analyze(text)
        low = self.ja.render(text, entries, 50, 0, "", {}, 1)
        high = self.ja.render(text, entries, 100, 0, "", {}, 1)
        self.assertGreater(len(high.picks), len(low.picks))
        self.assertIn("勉強しています (study)", high)
        self.assertIn("食べました (eat)", high)
        self.assertNotIn("(eat)", low)
        self.assertEqual(self.ja.render(text, entries, 0, 0, "", {}, 1), text)
        for p in high.picks:
            self.assertEqual(text[p.token.start:p.token.end], p.token.surface)
        pick = next(p for p in high.picks if p.token.lemma == "食べる")
        self.assertEqual(lookup_word(self.ja, text, pick.token.start, pick).key, "食べる")
        filtered = [e for e in entries if self.ja.word_key(e.token) != "食べる"]
        self.assertNotIn("(eat)", self.ja.render(text, filtered, 100, 0, "", {}, 1))

    def test_duration_question(self):
        self.check_hint("駅まで歩いて何分かかりますか。", "何分", "how many minutes")
