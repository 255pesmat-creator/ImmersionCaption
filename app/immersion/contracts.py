"""Shared types. Offsets refer to the original caption, in Python characters."""
from dataclasses import dataclass
from typing import NamedTuple, Protocol


@dataclass(frozen=True, slots=True)
class Token:
    start: int
    end: int
    surface: str
    lemma: str
    reading: str
    pos: str
    subtype: str
    unknown: bool


class Entry(NamedTuple):
    token: Token
    senses: list[str]


@dataclass(frozen=True)
class Pick:
    token: Token
    value: str
    score: int


@dataclass(frozen=True)
class Definition:
    word: str
    pronunciations: tuple[tuple[str, str], ...]
    meanings: tuple[str, ...]
    lemma: str = ""
    pos: str = ""
    language: str = ""
    key: str = ""
    start: int = 0
    end: int = 0
    context_gloss: str = ""


class SourceLine(str):
    """Keep the recognized language attached when a caption is frozen or redrawn."""

    def __new__(cls, text, language=None):
        obj = super().__new__(cls, text)
        obj.language = language
        return obj


class StudyLine(str):
    source: str = ""
    spans: tuple[tuple[int, int], ...] = ()
    picks: tuple[Pick, ...] = ()


class LanguageModule(Protocol):
    code: str
    name: str
    def lookup(self, text: str, offset: int, pick: Pick | None = None) -> Definition | None: ...
    def matches(self, text: str, *, automatic: bool) -> bool: ...
    def analyze(self, text: str) -> list[Entry]: ...
    def render(self, text: str, entries: list[Entry], density: int, offset: int,
               english: str, history: dict, key: int) -> str: ...
    def carry(self, text: str, previous: str | None) -> str: ...
