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
                  "Summarize this conversation in one factual English sentence.")
