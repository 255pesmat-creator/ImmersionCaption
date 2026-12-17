"""Build locally. Use --publish only from the tested, tagged GitHub checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
VERSION = runpy.run_path(str(ROOT / "app/__init__.py"))["__version__"]
TAG = "v" + VERSION + "-alpha"
OUT = ROOT / "dist" / ("v" + VERSION)
SETUP = OUT / f"ImmersionCaption-{VERSION}-Setup.exe"
ZIP = OUT / f"ImmersionCaption-{VERSION}-Portable.zip"
SUMS = OUT / "SHA256.txt"
DOCS = ("libsndfile-COPYING.txt", "SoundFile-LICENSE.txt", "LICENSE", "THIRD_PARTY_NOTICES.md", "START-HERE.txt", "pack-host.txt")
REPO = "255pesmat-creator/ImmersionCaption"


def run(*args, **opts):
    subprocess.run(args, check=True, cwd=ROOT, **opts)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def assets_for_release():
    return (SETUP, ZIP, *sorted(OUT.glob("*-Japanese-*.zip")))


def checksums():
    return "".join(f"{sha(p)}  {p.name}\n" for p in assets_for_release())


def build():
    if sys.version_info[:2] != (3, 12) or sys.platform != "win32":
        raise SystemExit("Use Python 3.12 on Windows x64.")
    compiler = shutil.which("ISCC") or next((p for p in (
        Path(os.environ["LOCALAPPDATA"]) / "Programs/Inno Setup 6/ISCC.exe",
        Path(os.environ["ProgramFiles(x86)"]) / "Inno Setup 6/ISCC.exe"
    ) if p.is_file()), None)
    if not compiler:
        raise SystemExit("Install Inno Setup 6 first.")
    app = OUT / "ImmersionCaption"
    if any(p.exists() for p in (SETUP, ZIP, app)):
        raise SystemExit("Archive the previous build first or choose a new version.")
    run(sys.executable, "-m", "unittest", "discover", "-s", "tests")
    run(sys.executable, "-m", "PyInstaller", "AppLiveCaption.spec", "--distpath", OUT,
        env=dict(os.environ, ALC_CORE_ONLY="1", ALC_CONSOLE="0"))
    package(compiler)


def package(compiler):
    app = OUT / "ImmersionCaption"
    for name in DOCS:
        shutil.copy2(ROOT / name, app / name)
    run(compiler, "/Q", f"/DAppVersion={VERSION}", f"/DDist={app}", f"/O{OUT}", "installer/AppLiveCaption.iss")
    with ZipFile(ZIP, "x", ZIP_DEFLATED, compresslevel=4) as z:
        z.writestr("ImmersionCaption/ImmersionCaption.portable", "")
        for file in sorted(app.rglob("*")):
            if file.is_file():
                relative = file.relative_to(app)
                if relative.parts[0] not in (*DOCS, "_internal", "ImmersionCaption.exe"):
                    raise RuntimeError(f"Unexpected file {relative}")
                z.write(file, file.relative_to(OUT))
    with ZipFile(ZIP) as z:
        if z.testzip() or "ImmersionCaption/pack-host.txt" not in z.namelist():
            raise RuntimeError("Invalid archive")
    SUMS.write_text(checksums(), encoding="utf8")
    print(checksums())


def verify_downloads():
    # Keep the two places users find Windows downloads aligned with the uploaded assets.
    base = f"https://github.com/{REPO}/releases/download/{TAG}/"
    for name in ("README.md", "RELEASE.md"):
        text = (ROOT / name).read_text("utf8")
        for asset in (SETUP, ZIP, SUMS):
            if f"]({base}{asset.name})" not in text:
                raise SystemExit(f"Missing {asset.name} link in {name}")
    if SUMS.read_text("utf8") != checksums():
        raise SystemExit("Build digest mismatch")


def publish():
    gh = os.environ.get("GH_EXE", "gh")
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
    if git("status", "--porcelain") or git("rev-parse", "HEAD") != git("rev-parse", TAG+"^{commit}"):
        raise SystemExit("Publish a clean tagged checkout.")
    verify_downloads()
    env = dict(os.environ, GODEBUG="http2client=0")
    repo = ["-R", REPO]
    run(gh, "release", "create", TAG, *repo, "--draft", "--prerelease", "--verify-tag", "--title",
        f"ImmersionCaption {TAG}", "--notes-file", "RELEASE.md", env=env)
    assets = (*assets_for_release(), SUMS)
    run(gh, "release", "upload", TAG, *assets, *repo, env=env)
    data = json.loads(subprocess.check_output([gh, "release", "view", TAG, *repo, "--json", "assets,isDraft"], cwd=ROOT))
    expected = {p.name: "sha256:"+sha(p) for p in assets}
    if not data["isDraft"] or {a["name"]: a["digest"] for a in data["assets"]} != expected:
        raise SystemExit("Inspect the draft. Uploaded files differ from the build.")
    run(gh, "release", "edit", TAG, *repo, "--draft=false", "--prerelease", "--latest=false")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="Publish previously built and tested files on GitHub")
    if parser.parse_args().publish:
        publish()
    else:
        build()
