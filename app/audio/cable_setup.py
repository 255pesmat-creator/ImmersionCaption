"""Optional standard VB-CABLE for Windows. Only launch the verified vendor UI."""
import ctypes
from ctypes import wintypes as wt
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
from urllib.request import build_opener
import zipfile

from ..immersion.pack_store import SafeRedirect, Cancelled

URL = "https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack46.zip"
SIZE = 1324680
DIGEST = "bc44e8974191a5a2427d6c979e2dab08dbb09925f3f435dfa2f0ba3e45b6eb90"
SETUP = "VBCABLE_Setup_x64.exe"
SIGNER = "A77952D93229D0EC36E2543081EEA7D125732B9C"


def status():
    """Distinguish an absent driver from an installed but unusable endpoint."""
    from .devices import portaudio
    from .monitor import INPUT, endpoints
    from .output_lease import CABLE
    with portaudio() as api:
        sources, outputs = endpoints(api)
        names = {d["name"] for d in api.get_device_info_generator()}
    if len(sources) == 1 and CABLE in names and outputs:
        return "ready"
    if sources or INPUT in names or CABLE in names or any("vb-audio virtual cable" in n.lower() for n in names):
        return "format"
    import winreg
    for service in ("VBAudioVACMME", "VB-Cable"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, "SYSTEM\\CurrentControlSet\\Services\\" + service):
                return "restart"
        except FileNotFoundError:
            pass
    return "missing"


def verify(data):
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("The file does not match the approved VB-CABLE release. Nothing was run.")


def download(progress, stop):
    data = bytearray()
    with build_opener(SafeRedirect()).open(URL, timeout=15) as response:
        while True:
            if stop.is_set():
                raise Cancelled()
            block = response.read(65536)
            if not block:
                break
            data.extend(block)
            if len(data) > SIZE:
                raise ValueError("Unexpected VB-CABLE archive size.")
            progress(len(data) * 100 // SIZE)
    verify(data)
    return bytes(data)


def extract(data, folder):
    verify(data)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(folder)
    exe = folder / SETUP
    # Use Windows trust verification in addition to pinning the entire driver package.
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    command = ("$s = Get-AuthenticodeSignature -LiteralPath $env:IC_CABLE_SETUP; "
               "if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Thumbprint -ne '" + SIGNER + "') {exit 1}")
    result = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-Command", command],
                            env=dict(os.environ, PSModulePath=str(ps.parent / "Modules"), IC_CABLE_SETUP=str(exe)), timeout=45,
                            creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True)
    if result.returncode:
        raise ValueError("Windows could not verify VB-Audio’s installer signature. Nothing was run.")
    return exe


class _LaunchInfo(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("mask", wt.ULONG), ("owner", wt.HWND),
                ("verb", wt.LPCWSTR), ("file", wt.LPCWSTR), ("params", wt.LPCWSTR),
                ("directory", wt.LPCWSTR), ("show", ctypes.c_int), ("instance", wt.HINSTANCE),
                ("id_list", wt.LPVOID), ("class_name", wt.LPCWSTR), ("key", wt.HKEY),
                ("hotkey", wt.DWORD), ("icon", wt.HANDLE), ("process", wt.HANDLE)]


def _launch(exe, owner):
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    # SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC. Keep all driver files until setup exits.
    info = _LaunchInfo(ctypes.sizeof(_LaunchInfo), 0x140, owner, "runas", str(exe), None, str(exe.parent), 1)
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        error = ctypes.get_last_error()
        if error == 1223:
            raise Cancelled()
        raise ctypes.WinError(error)
    if not info.process:
        raise OSError("The installer did not return a process handle.")
    handle = wt.HANDLE(info.process)
    try:
        if kernel.WaitForSingleObject(handle, wt.DWORD(0xffffffff)) != 0:
            raise ctypes.WinError(ctypes.get_last_error())
        code = wt.DWORD()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
            raise ctypes.WinError(ctypes.get_last_error())
        return code.value
    finally:
        kernel.CloseHandle(handle)


def install(data, owner):
    if status() != "missing":
        raise RuntimeError("VB-CABLE was detected. Check its status before continuing.")
    with tempfile.TemporaryDirectory(prefix="ImmersionCaption-VB-", ignore_cleanup_errors=True) as tmp:
        exe = extract(data, Path(tmp))
        return _launch(exe, owner)
