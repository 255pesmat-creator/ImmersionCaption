"""Per-user Chromium native messaging. Registration never takes over another copy."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys

from app.paths import app_dir, resource_dir

HOST = "org.immersioncaption.overlay"
KEY = r"Software\Google\Chrome\NativeMessagingHosts" + "\\" + HOST
EXT = resource_dir() / "browser"
FROZEN = getattr(sys, "frozen", False)
if not FROZEN:
    EXT = app_dir() / "browser_overlay" / "extension"
MANIFEST = EXT.parent / "native-host.json"
PROGRAM = Path(sys.executable) if FROZEN else EXT.parent / "native.cmd"


def package():
    return json.loads((EXT / "manifest.json").read_text("utf-8-sig"))


def origin():
    digest = hashlib.sha256(base64.b64decode(package()["key"])).hexdigest()
    ident = "".join(chr(97+int(c, 16)) for c in digest[:32])
    return f"chrome-extension://{ident}/"


# Verified against the public key from the store dashboard. Keep the local ID independent.
STORE_ID = "faonihhkkbbllpbgpdikbeehcoloehcl"


def allowed_origins():
    import re
    origins = [origin()]
    if STORE_ID:
        if not re.fullmatch("[a-p]{32}", STORE_ID):
            raise ValueError("Invalid Chrome Web Store item ID")
        store = f"chrome-extension://{STORE_ID}/"
        if store not in origins:
            origins.append(store)
    return origins


def description():
    return dict(name=HOST, description="ImmersionCaption word assistance", type="stdio",
                path=str(PROGRAM), allowed_origins=allowed_origins())


def owner():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            return Path(winreg.QueryValueEx(key, "")[0])
    except FileNotFoundError:
        return None


def status():
    current = owner()
    if current is None:
        return "Not registered"
    if current != MANIFEST:
        return "Registered to another copy of ImmersionCaption"
    try:
        if PROGRAM.is_file() and json.loads(MANIFEST.read_text("utf8")) == description():
            return "Registered for this Windows account"
    except (OSError, ValueError, KeyError):
        pass
    return "Registration needs repair"


def configure(enable):
    import winreg
    current = owner()
    if current and current != MANIFEST:
        if enable:
            raise RuntimeError("Another installation owns the browser helper. Disable it there first.")
        return
    if enable:
        if not PROGRAM.is_file():
            raise FileNotFoundError("Missing browser helper")
        temp = MANIFEST.with_suffix(".tmp")
        temp.write_text(json.dumps(description(), indent=2), encoding="utf8")
        temp.replace(MANIFEST)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(MANIFEST))
    else:
        if current:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
        if FROZEN:
            MANIFEST.unlink(missing_ok=True)


def record_contact(version):
    """Only the version and file modification time, never page or caption data."""
    import re
    from app.paths import local_data_dir
    if isinstance(version, str) and re.fullmatch(r"[0-9]{1,5}(?:[.][0-9]{1,5}){2,3}", version):
        try:
            (local_data_dir() / "browser-version.txt").write_text(version, encoding="ascii")
        except OSError:
            pass


def last_contact():
    from datetime import datetime
    from app.paths import local_data_dir
    p = local_data_dir() / "browser-version.txt"
    try:
        version = p.read_text(encoding="ascii")
        when = datetime.fromtimestamp(p.stat().st_mtime)
        return f"Last extension contact: {version} on {when:%Y-%m-%d at %H:%M}"
    except (OSError, ValueError):
        return "No extension contact yet. Open Saved in Brave, then refresh here."


def dispatch(args):
    """Called before Qt, single-instance locking and model startup."""
    if args in (["--register-browser"], ["--unregister-browser"]):
        try:
            configure(args[0] == "--register-browser")
            return 0
        except (OSError, ValueError, RuntimeError, KeyError):
            return 1
    if not args or not args[0].startswith("chrome-extension://"):
        return None
    if args[0] not in allowed_origins():
        return 1
    # A windowed PyInstaller executable has no Python standard streams.
    # Chromium supplies binary pipes via the inherited Win32 handles.
    import ctypes
    import msvcrt
    get = ctypes.windll.kernel32.GetStdHandle
    get.restype = ctypes.c_void_p
    def stream(number, mode, flags):
        fd = msvcrt.open_osfhandle(get(number), os.O_BINARY | flags)
        return os.fdopen(fd, mode, encoding="utf8")
    sys.stdin = stream(-10, "r", os.O_RDONLY)
    sys.stdout = stream(-11, "w", os.O_WRONLY)
    from browser_overlay.native import main
    try:
        main()
    except (EOFError, BrokenPipeError):
        pass
    except Exception:
        # A GUI exception dialog would block both Brave and uninstallation.
        from app.paths import log_dir
        import traceback
        try:
            (log_dir() / "browser-error.log").write_text(traceback.format_exc(), encoding="utf8")
        except OSError:
            pass
        return 1
    return 0
