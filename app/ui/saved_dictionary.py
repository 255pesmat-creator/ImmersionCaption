"""Dictionary previews for saved examples, independent of the active session."""
from dataclasses import replace

from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QWidget
from qfluentwidgets import isDarkTheme

from ..config import cfg
from ..immersion.contracts import Definition, SourceLine
from ..immersion.languages import lookup_word, resolve
from .async_utils import run_async
from .exclusions import ListWordHover, WordPopup
from .saved import example_html
from .workspace import LookupBrowser, definition_html


class SavedExamples(QWidget):
    def __init__(self, library):
        super().__init__(library.pages)
        self.library = library
        self.owner = self
        self.page = library.study
        self.detail = LookupBrowser(self)
        self.popup = WordPopup(self)
        self.ticket = 0
        cfg.hoverPreview.valueChanged.connect(self.dismiss)

    def watch(self, listing):
        self.hover = ListWordHover(listing, self.popup, lambda item: self.row(item)["word"], self.preview_list)

    def row(self, item):
        return self.library.filtered[self.library.listing.row(item)]

    def dismiss(self, *_):
        self.ticket += 1
        self.hover.cancel()
        self.popup.dismiss()
        self.detail.clear_emphasis()

    def reset(self):
        self.dismiss()
        self.detail.lines = ()

    def hideEvent(self, event):
        self.dismiss()
        super().hideEvent(event)

    def show_entry(self, row, note=""):
        self.reset()
        self.detail.setHtml(example_html(row) + note)
        # Only the headword and original sentence are lookup targets. QTextDocument
        # keeps <br> breaks inside a paragraph as Unicode line separators.
        block = self.detail.document().begin()
        lines = []
        if row["word"]:
            lines.append(SourceLine(row["word"], row["language"]))
            block = block.next()
        count = row["sentence"].count("\n") + 1
        source = "\u2028".join(block.text().split("\u2028")[:count])
        lines.append(SourceLine(source, row["language"]))
        self.detail.lines = lines

    def preview_list(self, item, rect):
        row = self.row(item)
        self.request(row, SourceLine(row["word"], row["language"]), 0, True, rect, True)

    def lookup(self, target, hover=None):
        text, offset, _ = target
        row = self.library.current
        if row and self.detail.lines:
            heading = bool(row["word"]) and text is self.detail.lines[0]
            self.request(row, text, offset, heading, None, hover is not None)

    def request(self, row, text, offset, heading, rect, hover):
        module = resolve(row["language"] or self.page.profile, text)
        if not hasattr(module, "lookup"):
            return
        self.ticket += 1
        ticket = self.ticket
        browser = self.library.listing if rect else self.detail

        def query():
            if not heading:
                return lookup_word(module, text, offset, translation=row["translation"])
            # Reuse sentence context for inflected words and ambiguous readings.
            start = row["word_start"]
            if start is not None and row["sentence"].startswith(text, start):
                entry = lookup_word(module, row["sentence"], start, translation=row["translation"])
            else:
                entry = module.lookup(text, 0)
            if entry and entry.word == text:
                return replace(entry, start=0, end=len(text))
            return Definition(str(text), (), tuple(row["meanings"].splitlines()),
                              lemma=row["lemma"], language=module.code,
                              key=row["lemma"] or str(text), end=len(text))

        def ready(entry):
            if ticket != self.ticket or not entry or not self.isVisible():
                return
            if hover and not cfg.get(cfg.hoverPreview):
                return
            if rect:
                target = self.hover.target()
                if not target or self.row(target[0])["id"] != row["id"] or QApplication.widgetAt(QCursor.pos()) is not browser.viewport():
                    return
            elif hover:
                current = browser.target_at(browser.viewport().mapFromGlobal(QCursor.pos()))
                if not browser.pointer_here() or not current or current[0] is not text or not entry.start <= current[1] < entry.end:
                    return
            dim = "#abb1c9" if isDarkTheme() else "#68718a"
            self.popup.present(browser, entry, definition_html(entry, 14, dim, True), rect)

        run_async(query, ready, self)
