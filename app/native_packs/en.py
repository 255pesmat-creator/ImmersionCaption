"""Bundled English assistance. Uses the already loaded speech model."""
from .contracts import NativePack


class WhisperEnglish:
    target = "en"
    live_translate = True

    @staticmethod
    def matches_subtitles(text):
        import re
        words = re.findall(r"[a-z]+", text.lower())
        hints = set("i the you are we is it that this what where why how my your have not don hello thanks thank yes please can just".split())
        letters = [c for c in text if c.isalpha()]
        return (bool(letters) and sum(c.isascii() for c in letters) >= .9 * len(letters)
                and len(hints.intersection(words)) >= min(2, len(words)//5 + 1))

    @staticmethod
    def subtitle_context(text):
        from .english_context import dialogue
        return dialogue(text)

    def supports(self, model):
        return bool(model.translate)

    def translate(self, backend, audio, source):
        return backend.transcribe(audio, source, None, True, True).text


PACK = NativePack("en", "English", WhisperEnglish(),
                  "Summarize the dialogue in one short factual English sentence. "
                  "Paraphrase only what was said. Do not add details.",
                  question_instruction="Report the last question in one short English sentence beginning "
                                       "with 'Someone asks'. Do not answer it or invent details.",
                  retry_instruction="State the main topic of the dialogue in one brief English sentence. "
                                    "Do not quote, guess or add details.")
