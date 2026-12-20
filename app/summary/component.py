"""Pinned Windows CPU runtime and model, installed as one optional component."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import shutil
import tempfile
from urllib.request import Request, build_opener
import zipfile

from ..paths import local_data_dir
from ..immersion.pack_store import SafeRedirect, Cancelled


@dataclass(frozen=True)
class Artifact:
    name: str
    url: str
    size: int
    sha: str


RUNTIME = Artifact('cpu.zip',
    'https://github.com/ggml-org/llama.cpp/releases/download/b13358/llama-b13358-bin-win-cpu-x64.zip',
    27351433, 'ac4bc027dd63c53e43baf0f9eedaeeedafc0e4abe71e482c0443bbc22fc500c6')
MODEL = Artifact('Qwen3-1.7B-Q4_K_M.gguf',
    'https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/d7f544eead698dbd1f15126ef60b45a1e1933222/Qwen3-1.7B-Q4_K_M.gguf',
    1107409472, 'b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897')
SERVER = 'llama-server.exe'


def folder():
    return local_data_dir() / 'summary' / 'qwen3-1.7b-b13358'


def installed(root=None):
    root = root or folder()
    try:
        return (root / MODEL.name).stat().st_size == MODEL.size and all(
            (root / name).is_file() for name in (SERVER, 'llama-server-impl.dll', 'llama.dll', 'ggml.dll'))
    except OSError:
        return False


def remove():
    root = folder()
    if root.exists():
        shutil.rmtree(root)


def install(progress, cancelled, source=None):
    """Stage on the destination drive. Never execute anything from an unchecked ZIP."""
    root = folder()
    if installed():
        return
    root.parent.mkdir(parents=True, exist_ok=True)
    total = MODEL.size + RUNTIME.size
    if shutil.disk_usage(root.parent).free < total + 180_000_000:
        raise OSError("Free up at least 1.4 GB for the summary component.")
    def check():
        if cancelled():
            raise Cancelled("Download cancelled.")
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp) / 'install'
        stage.mkdir()
        done = 0
        last = -1
        for item in (RUNTIME, MODEL):
            check()
            target = stage / item.name
            digest = hashlib.sha256()
            if source is None:
                stream = build_opener(SafeRedirect()).open(Request(item.url, headers={
                    'User-Agent': 'ImmersionCaption'}), timeout=25)
            else:
                stream = (Path(source) / item.name).open('rb')
            with stream, target.open('xb') as dst:
                while data := stream.read(256 * 1024):
                    check()
                    if dst.tell() + len(data) > item.size:
                        raise ValueError('Unexpected file size.')
                    digest.update(data)
                    dst.write(data)
                    done += len(data)
                    pct = done * 99 // total
                    if pct != last:
                        progress(pct)
                        last = pct
            if target.stat().st_size != item.size or digest.hexdigest() != item.sha:
                raise ValueError(f'Integrity check failed for {item.name}. Please retry.')
        with zipfile.ZipFile(stage / RUNTIME.name) as archive:
            for entry in archive.infolist():
                check()
                name = entry.filename
                if name in (SERVER, 'llama-server-impl.dll', 'llama.dll', 'llama-common.dll',
                            'mtmd.dll', 'libomp.dll', 'LICENSE-LLVM-OpenMP', 'ggml.dll', 'ggml-base.dll') or (
                        name.startswith('ggml-cpu-') and name.endswith('.dll') and name.isascii()
                        and all(c.isalnum() or c in '.-_' for c in name)):
                    with archive.open(entry) as src, (stage / name).open('xb') as dst:
                        shutil.copyfileobj(src, dst)
        (stage / RUNTIME.name).unlink()
        if not (stage / SERVER).is_file():
            raise ValueError('Missing CPU runtime.')
        check()
        if root.exists():
            if installed():
                return
            raise ValueError('Incomplete installation. Remove the component and try again.')
        stage.rename(root)
        progress(100)
