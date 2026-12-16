"""Saved library card templates and explicit export actions."""
import json
import os
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QFormLayout, QGridLayout, QHBoxLayout, QVBoxLayout,
                               QTextBrowser, QMessageBox, QFileDialog)
from qfluentwidgets import BodyLabel, CheckBox, ComboBox, LineEdit, PushButton, PrimaryPushButton

from ..core import anki_export as anki
from qfluentwidgets import isDarkTheme
from ..paths import data_dir
from .async_utils import run_async


def settings():
    root = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or str(Path.home())
    defaults = dict(wordAudioVersion=1, deck="ImmersionCaption", folder=str(Path(root)/"ImmersionCaption"),
                    direct=False, preset="Context", templates={k: anki.defaults(k) for k in anki.PRESETS})
    try:
        cfg = json.loads((data_dir()/"anki.json").read_text("utf8"))
        if not isinstance(cfg, dict) or not isinstance(cfg.get("templates"), dict):
            return defaults
        for name in anki.PRESETS:
            template = cfg["templates"].setdefault(name, anki.defaults(name))
            if "wordAudioVersion" not in cfg and "audio" in template["front"] + template["back"]:
                template["back"].append("word_audio")
        cfg["wordAudioVersion"] = 1
        if (cfg["preset"] in anki.PRESETS and isinstance(cfg["direct"], bool)
                and all(isinstance(cfg[k], str) and cfg[k].strip() for k in ("deck", "folder"))
                and all(isinstance(cfg["templates"][name]["highlight"], bool)
                        and all(isinstance(cfg["templates"][name][side], list)
                                and all(k in anki.FIELDS for k in cfg["templates"][name][side])
                                for side in ("front", "back")) for name in anki.PRESETS)):
            return cfg
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return defaults


class Templates(QDialog):
    def __init__(self, row, parent):
        super().__init__(parent)
        self.setWindowTitle("Anki · Cards & deck")
        self.setObjectName("ankiCards")
        bg = "#252525" if isDarkTheme() else "#f7f7f7"
        self.setStyleSheet(f"QDialog#ankiCards {{background:{bg};}}")
        self.cfg = settings()
        self.row = row
        box = QVBoxLayout(self)
        form = QFormLayout()
        box.addLayout(form)
        self.mode = ComboBox(self)
        self.mode.addItems(["Deck file (.apkg)", "Send to AnkiConnect"])
        self.mode.setCurrentIndex(int(self.cfg["direct"]))
        form.addRow(BodyLabel("One-click export", self), self.mode)
        self.deck = LineEdit(self)
        self.deck.setText(self.cfg["deck"])
        self.existing = ComboBox(self)
        self.existing.addItems([self.cfg["deck"]])
        self.fetch = PushButton("Load decks", self)
        self.fetch.clicked.connect(self.fetch_decks)
        targets = QHBoxLayout()
        targets.addWidget(self.deck, 1)
        targets.addWidget(self.existing, 1)
        targets.addWidget(self.fetch)
        form.addRow(BodyLabel("Deck", self), targets)
        self.loaded = False
        self.folder = PushButton(self)
        self.folder.setText("Choose export folder…")
        self.folder.clicked.connect(self.choose)
        form.addRow(BodyLabel("Deck files", self), self.folder)
        self.hint = BodyLabel(self)
        self.hint.setWordWrap(True)
        box.addWidget(self.hint)
        self.mode.currentIndexChanged.connect(self.describe)
        self.describe()
        self.preset = ComboBox(self)
        self.preset.addItems(list(anki.PRESETS))
        self.preset.setCurrentText(self.cfg["preset"])
        box.addWidget(self.preset)
        box.addWidget(BodyLabel("Choose Front, Back, Both or Off for each field.", self))
        grid = QGridLayout()
        box.addLayout(grid, 1)
        self.choices = {}
        for i, (key, label) in enumerate(anki.FIELDS.items()):
            choice = ComboBox(self)
            choice.addItems(["Off", "Front", "Back", "Both"])
            choice.currentIndexChanged.connect(self.changed)
            grid.addWidget(BodyLabel(label, self), i, 0)
            grid.addWidget(choice, i, 1)
            self.choices[key] = choice
        self.preview = QTextBrowser(self)
        self.preview.setMinimumWidth(260)
        grid.addWidget(self.preview, 0, 2, len(self.choices), 1)
        self.highlight = CheckBox("Highlight the saved word", self)
        box.addWidget(self.highlight)
        self.highlight.toggled.connect(self.changed)
        self.preset.currentIndexChanged.connect(self.load)
        buttons = QHBoxLayout()
        box.addLayout(buttons)
        reset = PushButton("Reset template", self)
        reset.clicked.connect(self.reset)
        buttons.addWidget(reset)
        buttons.addStretch()
        cancel = PushButton("Cancel", self)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        apply = PrimaryPushButton("Save settings", self)
        apply.clicked.connect(self.accept)
        buttons.addWidget(apply)
        self.load()
        self.resize(620, 600)

    def fetch_decks(self):
        self.fetch.setEnabled(False)
        self.hint.setText("Reading the active Anki profile…")

        def done(names):
            previous = self.existing.currentText()
            self.existing.clear()
            self.existing.addItems(names)
            if previous in names:
                self.existing.setCurrentText(previous)
            self.loaded = bool(names)
            self.fetch.setEnabled(True)
            self.hint.setText("Choose the destination deck above. Only the selected card is sent." if names else "No decks found.")

        def failed(reason):
            self.fetch.setEnabled(True)
            self.hint.setText(reason)

        run_async(anki.decks, done, self, failed)

    def describe(self, *_):
        direct = bool(self.mode.currentIndex())
        self.deck.setVisible(not direct)
        self.existing.setVisible(direct)
        self.fetch.setVisible(direct)
        self.hint.setText(("Direct send uses the active Anki profile and requires AnkiConnect (2055492159) "
                           "on this PC. Deck files remain available.") if self.mode.currentIndex() else
                          "Open exported files in Anki to import them. Folder: " + self.cfg["folder"])
        self.folder.setToolTip(self.cfg["folder"])
        if direct and not self.loaded and self.fetch.isEnabled():
            self.fetch_decks()

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, "Export folder", self.cfg["folder"])
        if path:
            self.cfg["folder"] = path
            self.describe()

    def reset(self):
        name = self.preset.currentText()
        self.cfg["templates"][name] = anki.defaults(name)
        self.load()

    def load(self, *_):
        self.loading = True
        self.cfg["preset"] = self.preset.currentText()
        self.layout_cfg = self.cfg["templates"][self.cfg["preset"]]
        for k, choice in self.choices.items():
            choice.setCurrentIndex(int(k in self.layout_cfg["front"]) + 2 * int(k in self.layout_cfg["back"]))
        self.highlight.setChecked(self.layout_cfg["highlight"])
        self.loading = False
        self.changed()

    def changed(self, *_):
        if self.loading:
            return
        for i, side in enumerate(("front", "back"), 1):
            self.layout_cfg[side] = [k for k, choice in self.choices.items() if choice.currentIndex() & i]
        self.layout_cfg["highlight"] = self.highlight.isChecked()
        if self.row:
            front, back = anki.render(self.row, self.layout_cfg, "▶ Sentence audio" if self.row["size"] else "",
                                      "▶ Word audio" if self.row.get("word_size") else "")
            empty = "<i>No content for this example</i>"
            self.preview.setHtml('<style>.ic-focus{color:#168bd2}.ic-word{font-size:20px}</style>'
                                 f'<b>Front</b><p>{front or empty}</p><hr><b>Back</b><p>{back or empty}</p>')
        else:
            self.preview.setPlainText("Select a saved example to preview the card.")

    def accept(self):
        if self.mode.currentIndex() and not self.loaded and not self.cfg.get("direct"):
            QMessageBox.information(self, "Anki", "Open Anki and load your decks before enabling direct send.")
            return
        self.cfg["deck"] = self.existing.currentText() if self.mode.currentIndex() else self.deck.text().strip()
        self.cfg["direct"] = bool(self.mode.currentIndex())
        if not self.cfg["deck"] or any(not t["front"] or not t["back"] for t in self.cfg["templates"].values()):
            QMessageBox.warning(self, "Anki", "Enter a deck name and assign fields to both sides of each template.")
            return
        try:
            target = data_dir()/"anki.json"
            tmp = target.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.cfg, ensure_ascii=False), "utf8")
            os.replace(tmp, target)
        except OSError:
            QMessageBox.warning(self, "Anki", "Could not save card settings.")
            return
        super().accept()


class ExportBar:
    def __init__(self, page, layout):
        self.page = page
        self.busy = False
        line = QHBoxLayout()
        layout.addLayout(line)
        self.export = PrimaryPushButton(page)
        self.export.clicked.connect(lambda: self.start(False))
        self.all = PushButton("Export all", page)
        self.all.clicked.connect(lambda: self.start(True))
        configure = PushButton("Cards & deck", page)
        configure.clicked.connect(self.configure)
        self.connect = PushButton("Choose Anki deck", page)
        self.connect.clicked.connect(lambda: self.configure(True))
        self.folder = PushButton("Open folder", page)
        self.folder.clicked.connect(self.open_folder)
        self.file = PushButton("Filtered .apkg", page)
        self.file.clicked.connect(lambda: self.start(True, file_only=True))
        for button in (self.export, self.all, self.connect, configure, self.file, self.folder):
            line.addWidget(button)
        line.addStretch()
        self.destination = BodyLabel(page)
        self.destination.setTextFormat(Qt.PlainText)
        self.destination.setWordWrap(True)
        layout.addWidget(self.destination)
        self.status = BodyLabel(page)
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        self.status.hide()
        layout.addWidget(self.status)
        self.refresh()

    def refresh(self):
        self.cfg = settings()
        self.connect.setVisible(not self.cfg["direct"])
        self.file.setVisible(self.cfg["direct"])
        self.destination.setText(self.cfg["preset"] + "  ·  " + ("Anki deck: " if self.cfg["direct"] else "Deck file: ") +
                                 self.cfg["deck"] + "    ·    Shift-click range    ·    Ctrl-click individual")
        self.export.setToolTip(self.cfg["preset"] + " · " + self.cfg["deck"] +
                               (" · Active Anki profile" if self.cfg["direct"] else " · " + self.cfg["folder"]))
        self.all.setToolTip("All examples matching the current search and filter. Clear filters to include the whole library.")
        self.file.setToolTip("Write all visible examples to one .apkg file.")
        self.enable()

    def selection(self):
        return sorted(i.row() for i in self.page.listing.selectedIndexes())

    def enable(self):
        n = len(self.selection())
        total = self.page.listing.count()
        direct = self.cfg["direct"]
        self.export.setText(("Send selected" if direct else "Export selected") + f" ({n})")
        scope = "filtered" if total < len(self.page.rows) else "all"
        self.all.setText(("Send " if direct else "Export ") + f"{scope} ({total})")
        self.export.setEnabled(not self.busy and n > 0)
        self.all.setEnabled(not self.busy and total > 0)
        self.file.setEnabled(not self.busy and total > 0)
        if hasattr(self.page, "edit"):
            self.page.edit.setEnabled(n == 1 and self.page.listing.currentRow() in self.selection())
            self.page.delete.setEnabled(self.page.edit.isEnabled())

    def configure(self, direct=False):
        dialog = Templates(self.page.current, self.page)
        if direct:
            dialog.mode.setCurrentIndex(1)
        if dialog.exec():
            self.refresh()

    def open_folder(self):
        path = Path(self.cfg["folder"])
        if not path.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.status.setText("Export a deck first or choose an existing export folder.")
            self.status.show()

    def start(self, batch, file_only=False):
        cfg = self.cfg
        targets = self.page.filtered if batch else [self.page.filtered[i] for i in self.selection()]
        if self.busy or not targets:
            return
        rows = [dict(r) for r in targets]
        direct = cfg["direct"] and not file_only
        if direct and len(rows) > 1:
            answer = QMessageBox.question(self.page, "Send to Anki",
                f"Send {len(rows)} cards to {cfg['deck']} in the active Anki profile?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        layout = cfg["templates"][cfg["preset"]]
        self.busy = True
        self.enable()
        self.status.setText(f"Processing {len(rows)} examples…")
        self.status.show()

        def work():
            if direct:
                sent, skipped, reason = anki.send_many(rows, layout, cfg["deck"])
                message = f"Sent {sent} to {cfg['deck']}."
                if skipped:
                    message += f" Skipped {skipped}. {reason}"
                return message
            path = anki.package(rows, layout, cfg["deck"], cfg["folder"])
            return f"Exported {len(rows)} to {path.name}. Open the file in Anki to import."

        run_async(work, self.finish, self.page, lambda message: self.finish("Export failed. " + message))

    def finish(self, message):
        self.busy = False
        self.enable()
        self.status.setText(message)
        self.status.show()

