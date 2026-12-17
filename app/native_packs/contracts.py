"""Native assistance is independent of speech recognition and Qt localization."""
from dataclasses import dataclass
from typing import Protocol


class TranslationProvider(Protocol):
    target: str
    live_translate: bool

    def supports(self, model) -> bool: ...
    def translate(self, backend, audio, source: str | None) -> str: ...


@dataclass(frozen=True, slots=True)
class NativePack:
    code: str
    name: str
    provider: TranslationProvider
    summary_instruction: str
    question_instruction: str = ""
    retry_instruction: str = ""

    def __post_init__(self):
        if not self.code or self.provider.target != self.code:
            raise ValueError("Translation provider must match the native language")

    def same_language(self, source):
        return source == self.code

    def supports(self, model):
        return model is not None and self.provider.supports(model)

    def translate(self, backend, audio, source):
        return self.provider.translate(backend, audio, source or None)
