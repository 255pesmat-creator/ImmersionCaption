"""Bundled English assistance. Uses the already loaded speech model."""
from .contracts import NativePack


class WhisperEnglish:
    target = "en"
    live_translate = True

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
