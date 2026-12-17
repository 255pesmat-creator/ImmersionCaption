from unittest import TestCase
from unittest.mock import patch

from app.immersion.packs.ja.japanese import Token
from app.immersion.packs.ja.mix import analyze, gloss, mix


class MixTests(TestCase):
    def setUp(self):
        self.text = "友達と映画。"
        self.words = [(Token(0, 2, "友達", "友達", "", "名詞", "普通名詞", False), ["friend; companion"]),
                      (Token(3, 5, "映画", "映画", "", "名詞", "普通名詞", False), ["movie; film"])]

    def test_highlights_match_output_offsets(self):
        self.assertEqual(mix(self.text, self.words, 0), self.text)
        line = mix(self.text, self.words, 100)
        self.assertEqual(line, "friendとmovie。")
        self.assertEqual([line[a:b] for a, b in line.spans], ["friend", "movie"])

    def test_density_over_many_captions(self):
        lines = [mix(self.text, self.words, 10, n) for n in range(0, 100, 2)]
        self.assertEqual(sum(len(getattr(line, "spans", ())) for line in lines), 10)

    def test_preference_respects_spacing_and_density(self):
        from app.immersion.languages import MODULES
        ja = MODULES["ja"]
        def replay(preferred, density):
            history = {}
            for n in range(1, 13):
                history[n] = ja.render(self.text, self.words, density, (n-1)*2, "", history, n,
                                       preferred=preferred)
            return list(history.values())
        normal = replay(set(), 50)
        chosen = replay({"映画"}, 50)
        self.assertEqual(chosen[0], "友達とmovie。")
        self.assertNotIn("movie", chosen[1])
        self.assertGreater(sum("movie" in s for s in chosen), sum("movie" in s for s in normal))
        self.assertTrue(all(len(s.picks) <= 1 for s in chosen))
        self.assertEqual(replay({"映画"}, 0), [self.text]*12)
        self.assertEqual(replay({"映画"}, 100), ["friendとmovie。"]*12)

    def test_context(self):
        self.assertEqual(gloss(["to hang", "to make (a call)"], "I made a call."), "call")
        self.assertEqual(gloss(["to hang", "to wear"], "It is raining."), "")
        self.assertEqual(gloss(["movie; film"], "A good film."), "film")

    def test_mondai_context(self):
        from app.immersion.packs.ja.mix import carry
        def hint(text, english=""):
            start = text.index("問題")
            token = Token(start, start+2, "問題", "問題", "モンダイ", "名詞", "普通名詞", False)
            return mix(text, [(token, ["question (e.g. on a test); problem", "issue"])], 100, english=english)
        for suffix in ("ない", "はない", "がなかった", "ありません", "なく", " ないです", "を解決する"):
            line = hint("いいえ、問題"+suffix, "No question.")
            self.assertEqual(line, "いいえ、problem"+suffix)
            self.assertEqual(line.spans, ((4,11),))
        self.assertEqual(hint("問題に答えて"), "questionに答えて")
        self.assertEqual(hint("試験の問題"), "試験のquestion")
        self.assertEqual(hint("この問題", "This issue"), "このissue")
        self.assertEqual(carry("問題ない", hint("問題", "A question")), "problemない")

    def test_polite_greeting(self):
        word = Token(4, 7, "ござい", "ござる", "", "動詞", "非自立可能", False)
        with patch("app.immersion.packs.ja.mix.Lexicon") as lex:
            lex.return_value.__enter__.return_value.analyze.return_value = [(word, ["to be", "to go"])]
            self.assertFalse(analyze("おはようございます。"))

    def test_word_stays_selected_when_sentence_grows_or_moves(self):
        from dataclasses import replace
        from app.immersion.packs.ja.mix import carry
        dog = Token(0, 1, "犬", "犬", "イヌ", "名詞", "普通名詞", False)
        entry = (dog, ["dog", "spy"])
        first = mix("犬と", [entry], 25)
        self.assertEqual(first, "dogと")
        revised = "あ、犬と映画"
        movie = replace(self.words[1][0], start=4, end=6)
        entries = [(replace(dog, start=2, end=3), entry[1]), (movie, ["movie"])]
        self.assertEqual(mix(revised, entries, 25, previous=first), "あ、dogと映画")
        self.assertEqual(carry("犬と猫", first), "dogと猫")
        self.assertEqual(carry("猫と犬", first), "猫と犬")

    def test_late_english_refines_meaning_not_target(self):
        first = mix(self.text, self.words, 25)
        self.assertEqual(mix(self.text, self.words, 25, english="a film", previous=first), first)
        self.assertEqual(mix(self.text, self.words, 25, english="my companion", previous=first),
                         "companionと映画。")

    def test_recent_vocabulary_yields_to_new_words(self):
        self.assertEqual(mix(self.text, self.words, 25, recent={"友達"}), "友達とmovie。")
        self.assertEqual(mix(self.text, self.words, 100, recent={"友達"}), "friendとmovie。")

    def test_local_object_and_ambiguous_verbs(self):
        verb = Token(2, 4, "飲む", "飲む", "ノム", "動詞", "一般", False)
        entries = [(verb, ["to drink", "to swallow"])]
        self.assertEqual(mix("薬を飲む", entries, 100, english="drink"), "薬をtake")
        self.assertEqual(mix("水を飲む", entries, 100), "水をdrink")
        self.assertEqual(mix("何を飲む", entries, 100), "何を飲む")

    def test_conflicting_or_partial_context_is_not_evidence(self):
        self.assertEqual(gloss(["bank", "shore"], "the bank by the shore"), "")
        self.assertEqual(gloss(["rain", "shower"], "a train"), "")
        self.assertEqual(gloss(["cat", "feline"], "two cats"), "cat")

    def test_dont_split_verb_stems(self):
        verb = Token(0, 2, "食べ", "食べる", "タベ", "動詞", "一般", False)
        with patch("app.immersion.packs.ja.mix.Lexicon") as lex:
            lex.return_value.__enter__.return_value.analyze.return_value = [(verb, ["to eat"])]
            self.assertEqual(analyze("食べました"), [])

    def test_review_intervals_count_captions_once(self):
        from app.immersion.packs.ja.mix import spacing
        history = {}
        for n in range(1, 21):
            # Only one distinct word with two eligible occurrences at 50%.
            from dataclasses import replace
            token, senses = self.words[0]
            words = [(token, senses), (replace(token, start=3, end=5), senses)]
            line = mix("友達と友達", words, 50, weights=spacing(history, n))
            history[n] = line
            self.assertLessEqual(len(line.spans), 1)
        self.assertEqual([n for n, line in history.items() if line.picks], [1, 4, 10, 20])
        self.assertEqual(mix(self.text, self.words, 100, weights=spacing(history, 21)), "friendとmovie。")
        self.assertEqual(mix(self.text, self.words, 50, weights=spacing(history, 21)), "友達とmovie。")
        self.assertEqual(spacing(history, 42), {})

    def test_sentence_boundaries_and_verb_forms(self):
        from dataclasses import replace
        verb = Token(0, 2, "見る", "見る", "ミル", "動詞", "一般", False)
        senses = ["to watch", "to see"]
        entries = [(verb, senses), (replace(verb, start=3, end=5), senses)]
        self.assertEqual(mix("見る。見る。", entries, 100, english="I watched. I saw."), "watch。see。")
        self.assertEqual(mix("見る。見る。", entries, 100, english="I watched."), "見る。見る。")
        self.assertEqual(gloss(["child", "kid"], "Two children."), "child")

    def test_compact_and_local_glosses(self):
        station = Token(0, 1, "駅", "駅", "エキ", "名詞", "普通名詞", False)
        self.assertEqual(mix("駅まで", [(station, ["railway station; train station"])], 25), "stationまで")
        verb = Token(3, 6, "下ろす", "下ろす", "オロス", "動詞", "一般", False)
        entries = [(verb, ["to lower", "to withdraw"])]
        self.assertEqual(mix("お金を下ろす", entries, 100), "お金をwithdraw")
        self.assertEqual(mix("荷物を下ろす", entries, 100, english="withdraw"), "荷物をunload")

    def test_repeat_limit_above_half_density(self):
        from dataclasses import replace
        first, senses = self.words[0]
        entries = [(first, senses), (replace(first, start=3, end=5), senses)]
        self.assertEqual(mix("友達と友達", entries, 80), "friendと友達")
        self.assertEqual(mix("友達と友達", entries, 100), "friendとfriend")

    def test_pack_filter_preserves_unknown_ratings(self):
        from dataclasses import replace
        from app.immersion.languages import MODULES
        m = MODULES["ja"]
        word, senses = self.words[0]
        words = [(replace(word, common=level), senses) for level in (True, False, None)]
        self.assertEqual(m.filter_entries(words, "Common words only"), [words[0], words[2]])
        self.assertEqual(m.filter_entries(words, "Skip common words"), words[1:])
        self.assertEqual(m.filter_entries(words, "All vocabulary"), words)

    def test_phrases_and_local_readings(self):
        phrase = Token(0, 5, "気をつける", "気をつける", "", "動詞", "慣用句", False)
        self.assertEqual(mix("気をつける", [(phrase, ["to be careful", "to attend"])], 100), "be careful")
        verb = Token(3, 5, "消す", "消す", "ケス", "動詞", "一般", False)
        self.assertEqual(mix("電気を消す", [(verb, ["to erase", "to put out"])], 100), "電気をturn off")
