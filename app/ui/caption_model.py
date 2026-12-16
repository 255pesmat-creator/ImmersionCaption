"""Caption lines shared by the Live Captions page and the overlay."""

from __future__ import annotations

import collections
from typing import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor


class CaptionModel(QObject):
    changed = Signal()
    cleared = Signal()

    def __init__(self, max_lines: int = 200, parent=None):
        super().__init__(parent)
        self.finals: collections.deque[str] = collections.deque(maxlen=max_lines)
        self.review_key = None
        self.spans = {}  # Same final_count keys as translations and vocabulary.
        self.partial = ""
        self.partial_stable = ""
        self.final_count = 0  # finals added so far (the deque only keeps the newest)
        # Keyword highlighting (app/ui/keyword_service.py): the (start, end) spans to mark in a line.
        self.highlighter: Callable[[str], list[tuple[int, int]]] | None = None
        self.highlight_color = QColor("#ffc83d")

    def set_partial(self, text: str, stable: str) -> None:
        self.partial = text
        self.partial_stable = stable
        self.changed.emit()

    def add_final(self, text: str, start=None, end=None) -> None:
        if text:
            self.finals.append(text)
            self.final_count += 1
            if start is not None and end is not None:
                self.spans[self.final_count] = (start, end)
            self.spans.pop(self.final_count - len(self.finals), None)
        self.partial = ""
        self.partial_stable = ""
        self.changed.emit()

    def clear(self) -> None:
        self.finals.clear()
        self.spans.clear()
        self.cleared.emit()
        self.review_key = None
        self.partial = ""
        self.partial_stable = ""
        self.changed.emit()

    def review(self, key):
        if self.review_key != key:
            self.review_key = key
            self.changed.emit()

    def visible(self):
        lines = list(self.finals)
        if self.review_key is None:
            return lines, self.partial, self.final_count
        count = max(0, len(lines) - (self.final_count - self.review_key))
        return lines[:count], "", self.review_key

    def last_lines(self, n: int) -> tuple[list[str], str]:
        """The newest ``n`` lines: (final lines, partial text). The partial counts as a line."""
        lines, partial, _ = self.visible()
        keep = n - 1 if partial else n
        return lines[-keep:] if keep > 0 else [], partial


class StudyFeeds(QObject):
    """A fixed row per enabled feed, with independent line wrapping and scrollback."""
    changed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.original = CaptionModel(parent=self)
        self.mixed = CaptionModel(parent=self)
        self.english = CaptionModel(parent=self)
        self.mixed.highlighter = lambda line: getattr(line, "spans", ())
        self.rows = []

    def publish(self, feeds):
        self.rows = []
        for label, model, lines, partial in feeds:
            model.finals.clear()
            model.finals.extend(lines)
            model.set_partial(partial, "")
            self.rows.append((label, model))
        self.changed.emit()
