"""Build a draft Web Store ZIP from a positive file list without changing the unpacked extension."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import hashlib
import json
import re
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEV = ROOT / "browser_overlay/extension"
STORE = DEV.parent / "store"
SHARED = """service.js settings.js recap-window.js summary.js playback.js sentence.js overlay.js
toggle.js library.html library.css library.js library-audio.js library-rules.js
library-clips.js library-cards.js""".split()
EXTRA = "store-worker.js store-entry.js setup.html setup.css setup.js privacy.html".split()


def files():
    manifest = json.loads((DEV / "manifest.json").read_text("utf-8-sig"))
    manifest.pop("key")
    if manifest["manifest_version"] != 3 or manifest["permissions"] != ["storage", "nativeMessaging", "scripting"]:
        raise ValueError("Review changed permissions before building")
    if manifest["host_permissions"] != ["https://www.youtube.com/*"]:
        raise ValueError("Review changed website access")
    manifest["description"] = ("Study Japanese on YouTube with furigana, word lookups and saved examples. "
                               "Requires the ImmersionCaption Windows app.")
    manifest["background"]["service_worker"] = "store-worker.js"
    script, = manifest["content_scripts"]
    if script["matches"] != manifest["host_permissions"]:
        raise ValueError("Unexpected content script scope")
    script["js"].insert(0, "store-entry.js")
    result = {name: (DEV / name).read_bytes() for name in SHARED}
    result.update({name: (STORE / name).read_bytes() for name in EXTRA})
    result["LICENSE.txt"] = (ROOT / "LICENSE").read_bytes()
    if not set(script["js"]).issubset(result):
        raise ValueError("Missing script")
    link = b'<a href="setup.html" style="color:var(--gold)">Setup</a>'
    result["library.html"] = result["library.html"].replace(b'</header>', link+b'</header>', 1)
    icons = {}
    # Package the existing Windows icon frames as PNGs with store padding.
    with Image.open(ROOT / "app/assets/app.ico") as ico:
        for size in (16, 32, 48, 128):
            name = icons[str(size)] = f"icons/{size}.png"
            frame = ico.ico.getimage((96, 96) if size == 128 else (size, size))
            if size == 128:
                canvas = Image.new("RGBA", (128, 128))
                canvas.paste(frame, (16, 16))
                frame = canvas
            buf = BytesIO()
            frame.save(buf, "PNG")
            result[name] = buf.getvalue()
    manifest["icons"] = icons
    manifest["action"]["default_icon"] = {s: icons[s] for s in ("16", "32")}
    result["manifest.json"] = json.dumps(manifest, indent=2).encode()
    return manifest["version"], result


def build():
    version, items = files()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Check version")
    folder = ROOT / "dist" / f"v{version}" / "web-store"
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / f"ImmersionCaption-{version}-Chrome.zip"
    with ZipFile(archive, "w") as package:
        for name, value in sorted(items.items()):
            package.writestr(ZipInfo(name), value, compress_type=ZIP_DEFLATED)
    with ZipFile(archive) as package:
        assert package.testzip() is None and set(package.namelist()) == set(items)
    (folder / "privacy.html").write_bytes(items["privacy.html"])
    (folder / "icon-128.png").write_bytes(items["icons/128.png"])
    (folder / "SHA256.txt").write_text(hashlib.sha256(archive.read_bytes()).hexdigest()+"  "+archive.name+"\n")
    print(archive)


if __name__ == "__main__":
    build()
