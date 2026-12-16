"""Language release controls shared by base packs and optional resources."""
import json
from threading import Event
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QInputDialog
from qfluentwidgets import PrimaryPushButton, ProgressBar
from ..config import cfg
from ..immersion.pack_store import source_for, check_url, Cancelled
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QHBoxLayout, QWidget, QMessageBox
from qfluentwidgets import PushButton, CaptionLabel, SubtitleLabel

from ..immersion import packs
from ..immersion.languages import MODULES
from .async_utils import run_async


class ReleasePanel(QWidget):
    def __init__(self, item, jump, parent):
        super().__init__(parent)
        self.item = item
        self.jump = jump
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 6)
        layout.addWidget(SubtitleLabel(item.name, self))
        self.info = CaptionLabel(self)
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.buttons = QHBoxLayout()
        layout.addLayout(self.buttons)
        self.install = self.action("Get update", lambda: parent.select("Pack downloads"))
        self.toggle = self.action("Disable", lambda: self.change(lambda: item.enable(item.disabled)))
        self.remove = self.action("Remove…", self.schedule)
        self.open = self.action("Pack settings", jump)
        self.buttons.addStretch()
        self.refresh()

    def action(self, label, slot):
        button = PushButton(label, self)
        self.buttons.addWidget(button)
        button.clicked.connect(slot)
        return button

    def refresh(self):
        item = self.item
        managed = item.folder.is_dir()
        folder = item.available_folder() if managed or item.component else Path(packs.__path__[0]) / item.code
        present = folder.is_dir()
        pending = item.pending().exists()
        version = item.version
        details = []
        if present:
            details.append("Installed" if managed else "Bundled")
            if not item.component:
                try:
                    meta = json.loads((folder / "pack.json").read_text("utf8"))
                    version = meta["version"]
                    if meta.get("dictionaries"):
                        details.append("Dictionary included")
                except (OSError, ValueError, KeyError, TypeError):
                    version = "unknown"
            try:
                size = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
                details.append(f"{size / 1048576:.1f} MB")
            except OSError:
                pass
            loaded = item.code in MODULES and not item.component
            if pending:
                details.append("Removal scheduled for next launch")
            elif item.disabled:
                details.append("Disables on restart" if loaded else "Disabled")
            elif not item.component:
                details.append("Active" if loaded else "Restart to load • Check logs if unavailable")
        else:
            details.append("Available from the matching release ZIP")
        self.info.setText("   •   ".join([f"v{version}", *details]))
        self.setVisible(present)
        self.install.setVisible(present and not managed and version != item.version)

        self.toggle.setVisible(present and not pending)
        self.toggle.setText("Enable" if item.disabled else "Disable")
        self.remove.setVisible(managed)
        self.remove.setText("Cancel removal" if pending else "Remove…")
        self.open.setVisible(not item.component and item.code in MODULES)

    def change(self, fn):
        try:
            fn()
            self.refresh()
        except OSError as exc:
            self.info.setText(str(exc))

    def schedule(self):
        marker = self.item.pending()
        if marker.exists():
            self.change(marker.unlink)
        elif QMessageBox.question(self, "Remove pack", f"Move the installed copy of {self.item.name} to the Recycle Bin on next launch? Any bundled copy will remain. Your preferences will be kept.") == QMessageBox.Yes:
            self.change(marker.touch)

class DownloadRow(QWidget):
    progress = Signal(int)
    changed = Signal()

    def __init__(self, item, parent):
        super().__init__(parent)
        self.item = item
        self.stop = None
        self.source = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 5, 0, 7)
        layout.addWidget(SubtitleLabel(item.name, self))
        self.info = CaptionLabel(self)
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.bar = ProgressBar(self)
        self.bar.hide()
        self.progress.connect(self.bar.setValue)
        layout.addWidget(self.bar)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.get = PrimaryPushButton("Download", self)
        self.get.setMinimumWidth(144)
        self.get.clicked.connect(self.start)
        self.manual = PushButton("Install from ZIP…", self)
        self.manual.clicked.connect(self.choose)
        self.cancel = PushButton("Cancel", self)
        self.cancel.clicked.connect(self.abort)
        for button in (self.get, self.manual, self.cancel):
            row.addWidget(button)
        row.addStretch()
        self.refresh()

    def refresh(self):
        if self.stop:
            return
        item = self.item
        folder = item.available_folder()
        present = folder.is_dir()
        current = present
        if present and not item.component:
            try:
                current = json.loads((folder / "pack.json").read_text("utf8"))["version"] == item.version
            except (OSError, ValueError, KeyError, TypeError):
                current = False
        try:
            self.source = source_for(item, cfg.get(cfg.packSource))
        except (ValueError, OSError):
            self.source = None
        remote = isinstance(self.source, str)
        self.manual.setVisible(not current)
        self.cancel.hide()
        self.bar.hide()
        self.can_enable = current and item.disabled
        self.get.setEnabled(not current or item.disabled)
        if current:
            label = "Enable" if item.disabled else "Installed"
            state = "Disabled" if item.disabled else "Up to date"
            if item.pending().exists():
                state = "Removal scheduled in Languages"
                self.get.setEnabled(False)
        else:
            label = "Download" if remote else "Install" if self.source else "Choose source…"
            state = "Online" if remote else "Local archive" if self.source else "No download host configured"
            if isinstance(self.source, Path) and not self.source.is_file():
                label, state = "Choose source…", "Archive missing from selected folder"
                self.source = None
            if item.component and item.code not in MODULES:
                state += " • Requires the language pack"
        self.get.setText(label)
        if current and not item.folder.is_dir() and state == "Up to date":
            state = "Bundled"
        if item.origin and self.source == item.origin and not current:
            from urllib.parse import urlsplit
            state = "From " + urlsplit(item.origin).hostname + (" • Requires the language pack" if item.code not in MODULES else "")
        size = "" if current else f"   •   {item.size/1e6:.1f} MB"
        self.info.setText(f"v{item.version}{size}   •   {state}")
        self.manual.setToolTip(item.filename)
        self.get.setToolTip(item.filename)

    def abort(self):
        if self.stop:
            self.stop.set()
            self.cancel.setEnabled(False)
            self.info.setText("Cancelling…")

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose " + self.item.filename, "", "ZIP archives (*.zip)")
        if path:
            self.begin(Path(path))

    def start(self):
        if self.can_enable:
            try:
                self.item.enable(True)
                self.finish()
            except OSError as exc:
                self.finish(str(exc))
        elif self.source:
            self.begin(self.source)
        else:
            self.parentWidget().choose_source()

    def begin(self, source):
        if self.stop:
            return
        self.stop = stop = Event()
        self.get.setEnabled(False)
        self.manual.hide()
        self.cancel.setEnabled(True)
        self.cancel.show()
        self.bar.setValue(0)
        self.bar.show()
        self.info.setText("Downloading and verifying…" if isinstance(source, str) else "Verifying and installing…")
        def job():
            try:
                self.item.install(source, self.progress.emit, stop.is_set)
            except Cancelled:
                return "Cancelled. No changes made."
        run_async(job, self.finish, self, self.finish)

    def finish(self, error=None):
        self.stop = None
        self.refresh()
        if error:
            self.info.setText(error + "  •  " + self.item.filename)
        else:
            self.info.setText("Ready to use." if self.item.component else "Restart ImmersionCaption to load this pack.")
            self.changed.emit()


class Downloads(QWidget):
    changed = Signal()

    def __init__(self, catalog, parent):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        note = CaptionLabel("Choose a language pack, then any optional voices or recordings. "
                            "The app verifies and installs each file automatically.", self)
        note.setWordWrap(True)
        layout.addWidget(note)
        self.rows = []
        for item in catalog:
            row = DownloadRow(item, self)
            row.changed.connect(self.changed)
            layout.addWidget(row)
            self.rows.append(row)
        layout.addSpacing(10)
        layout.addWidget(SubtitleLabel("Download source override", self))
        self.location = CaptionLabel(self)
        self.location.setWordWrap(True)
        layout.addWidget(self.location)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        for title, slot in (("Set server…", self.choose_source), ("Choose folder…", self.folder),
                            ("Use default", lambda: self.set_source(""))):
            button = PushButton(title, self)
            button.clicked.connect(slot)
            controls.addWidget(button)
        controls.addStretch()
        self.refresh()

    def refresh(self):
        for row in self.rows:
            row.refresh()
        source = cfg.get(cfg.packSource) or "Default • App releases and original recording providers"
        self.location.setText(source)

    def set_source(self, value):
        cfg.set(cfg.packSource, value)
        self.refresh()

    def folder(self):
        path = QFileDialog.getExistingDirectory(self, "Select the folder containing release ZIPs")
        if path:
            self.set_source(path)

    def offer(self, code, component):
        row = next((r for r in self.rows if (r.item.code, r.item.component) == (code, component)), None)
        if not row or row.stop or not row.get.isEnabled() or not (row.source or row.can_enable):
            return
        verb = row.get.text()
        size = "" if row.can_enable else f" ({row.item.size/1e6:.1f} MB)"
        message = QMessageBox(self)
        message.setWindowTitle("Pronunciation")
        message.setText(f"{verb} {row.item.name}{size}?")
        message.setInformativeText("Playback works offline once the voice is enabled.")
        confirm = message.addButton(verb + " and enable" if not row.can_enable else verb, QMessageBox.AcceptRole)
        message.addButton(QMessageBox.Cancel)
        message.exec()
        if message.clickedButton() is confirm:
            row.start()

    def choose_source(self):
        value, accepted = QInputDialog.getText(self, "Download server", "HTTPS folder containing the release ZIPs")
        if accepted:
            try:
                address = check_url(value.strip().rstrip("/"))
                if "?" in address or "#" in address:
                    raise ValueError("Enter the folder address without query parameters or fragments.")
                self.set_source(address)
            except ValueError as exc:
                self.location.setText(str(exc))
