"""Only catalogued archives may add executable code to the pack namespace."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import tempfile
import os
import sys
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
import zipfile

from app.paths import local_data_dir, app_dir


class Cancelled(Exception):
    pass


def check_url(url):
    parts = urlsplit(url)
    local = parts.scheme == "http" and parts.hostname in ("127.0.0.1", "::1")
    if not parts.hostname or parts.username is not None or not (local or parts.scheme == "https"):
        raise ValueError("Use an HTTPS address or a local test server.")
    return url


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, check_url(newurl))


def release_host():
    override = os.getenv("IMMERSION_PACK_URL", "").strip()
    if override:
        return override.rstrip("/")
    config = app_dir() / "pack-host.txt"
    if config.is_file():
        return config.read_text("utf-8-sig").strip().rstrip("/")
    return "https://github.com/255pesmat-creator/ImmersionCaption/releases/download/v0.9.1"


def source_for(item, source=""):
    if source:
        if "://" in source:
            return check_url(source.rstrip("/") + "/" + item.filename)
        return Path(source) / item.filename
    root = app_dir()
    folders = [root / "downloads", root]
    if getattr(sys, "frozen", False):
        folders.append(root.parent)
    else:
        folders.extend([root / "dist/v0.9.1", root / "dist/v0.9.0"])
    for folder in folders:
        if (folder / item.filename).is_file():
            return folder / item.filename
    host = release_host()
    return check_url(host + "/" + item.filename) if host else None


@dataclass(frozen=True)
class Release:
    code: str
    name: str
    version: str
    digest: str
    component: str = ""  # Optional data lives separately from executable packs.

    filename: str = ""
    size: int = 0

    @property
    def root(self):
        return local_data_dir() / "language-packs" / self.code / (self.component or "base")

    @property
    def folder(self):
        return self.root / self.digest / self.prefix

    @property
    def prefix(self):
        return f"components/{self.code}/{self.component}" if self.component else f"packs/{self.code}"

    @property
    def disabled(self):
        return (self.root / "disabled").exists()

    def enable(self, enabled):
        self.root.mkdir(parents=True, exist_ok=True)
        marker = self.root / "disabled"
        if enabled:
            marker.unlink(missing_ok=True)
        else:
            marker.touch()

    def install(self, source, progress=lambda percent: None, cancelled=lambda: False):
        def check():
            if cancelled():
                raise Cancelled("Installation cancelled.")

        check()
        self.root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.root) as work:
            archive = Path(work) / "release.zip"
            digest = hashlib.sha256()
            if isinstance(source, str) and "://" in source:
                request = Request(check_url(source), headers={"User-Agent": "ImmersionCaption"})
                stream = build_opener(SafeRedirect()).open(request, timeout=12)
            else:
                stream = open(source, "rb")
            count = 0
            with stream as src, archive.open("wb") as dst:
                for chunk in iter(lambda: src.read(128 * 1024), b""):
                    check()
                    count += len(chunk)
                    if self.size and count > self.size:
                        raise ValueError("Unexpected archive size. Choose the matching release.")
                    digest.update(chunk)
                    dst.write(chunk)
                    if self.size:
                        progress(int(75 * count / self.size))
            check()
            if digest.hexdigest() != self.digest:
                raise ValueError(f"Choose the verified {self.name} {self.version} ZIP supplied with this release.")
            stage = Path(work) / "stage"
            with zipfile.ZipFile(archive) as z:
                for path in z.namelist():
                    if not path.startswith(self.prefix + "/") or ".." in path.split("/") or chr(92) in path or ":" in path:
                        raise ValueError("Invalid pack layout")
                total = sum(i.file_size for i in z.infolist()) or 1
                written = 0
                for member in z.infolist():
                    check()
                    if member.is_dir():
                        continue
                    target = stage / member.filename
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(member) as src, target.open("xb") as dst:
                        for data in iter(lambda: src.read(256 * 1024), b""):
                            check()
                            dst.write(data)
                            written += len(data)
                            progress(75 + int(24 * written / total))
            folder = stage / self.prefix
            if not self.component:
                meta = json.loads((folder / "pack.json").read_text("utf8"))
                if (meta["code"], meta["version"], meta["api"]) != (self.code, self.version, 1):
                    raise ValueError("Incompatible pack")
            if not folder.is_dir():
                raise ValueError("Empty release")
            check()
            stage.rename(self.root / self.digest)
            self.enable(True)
            progress(100)

    def available_folder(self):
        if self.folder.is_dir():
            return self.folder
        return app_dir() / self.prefix

    def pending(self):
        return self.root / "remove-on-restart"

    def cleanup(self):
        if self.pending().exists():
            from PySide6.QtCore import QFile
            target = self.root / self.digest
            if not target.exists() or QFile.moveToTrash(str(target))[0]:
                self.pending().unlink(missing_ok=True)


CATALOG = (
    Release("ja", "Japanese", "1.5.0", "8888f72bc99714d8f1928ca8605565f6bd7424c0a53801cf7433d09cfdfff403",
            filename="ImmersionCaption-0.9.0-Japanese-1.5.0.zip", size=71056394),
    Release("ja", "Japanese voice · Mei", "1.0", "2c9dbabb928be69f1b230435cf8eb972786db30e041773a45d932035595e3dfe",
            "voice", "ImmersionCaption-0.9.0-Mei-1.0.zip", 27373812),
)


def component_folder(code, component):
    for item in CATALOG:
        if component and (item.code, item.component) == (code, component) and not item.disabled and item.available_folder().is_dir():
            return item.available_folder()
    return None
