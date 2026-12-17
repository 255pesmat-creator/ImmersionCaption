"""Component inventory and sequential installation. No inference engines are loaded here."""
import json
import shutil
from dataclasses import dataclass
from threading import Event
from typing import Callable

from .asr import cuda_libs
from .asr.hardware import nvidia_gpu, too_old_for_gpu_support, wants_legacy_engine
from .immersion.pack_store import Cancelled, source_for
from .models.catalog import get_model
from .models.downloader import DownloadCancelled, download_model
from .models.storage import is_downloaded, models_dir
from .paths import local_data_dir
from .summary import component as summary

BASE = "whisper-base"
LARGE = "whisper-large-v3"


@dataclass(frozen=True)
class Component:
    key: str
    title: str
    size: int
    ready: Callable[[], bool]
    install: Callable[[Callable[[int], None], Event], None]
    recommended: bool = False


def current_pack(item):
    folder = item.available_folder()
    if item.component:
        return folder.is_dir()
    try:
        return json.loads((folder / "pack.json").read_text("utf8"))["version"] == item.version
    except (OSError, ValueError, KeyError, TypeError):
        return False


def pack(item, source):
    def ready():
        return current_pack(item) and not item.disabled and not item.pending().exists()

    def install(report, stop):
        if item.pending().exists():
            raise ValueError("Removal scheduled. Restart before installing.")
        if current_pack(item):
            item.enable(True)
            return
        path = source_for(item, source)
        if not path:
            raise ValueError("No download source. Use Pack downloads to install offline.")
        item.install(path, report, stop.is_set)

    return Component(item.code + "/" + item.component, item.name,
                     0 if current_pack(item) else item.size, ready, install)


def transfer_model(info, progress, stop):
    if not is_downloaded(info):
        download_model(info, progress, stop)


def transfer_gpu(progress, stop, legacy):
    if cuda_libs.removal_scheduled():
        raise RuntimeError("GPU support is scheduled for removal. Restart before installing.")
    cuda_libs.download(progress, stop, legacy=legacy)


def speech(info, title):
    def install(report, stop):
        transfer_model(info, lambda p: report(p.done * 100 // max(p.total, 1)), stop)

    return Component(info.id, title, info.size_mb * 1_000_000, lambda: is_downloaded(info), install, True)


def acceleration(gpu):
    legacy = wants_legacy_engine(gpu)

    def install(report, stop):
        transfer_gpu(lambda done, total, _: report(done * 100 // max(1, total)), stop, legacy)

    return Component("cuda", "GPU acceleration · " + gpu.name, cuda_libs.download_size(legacy),
                     lambda: not cuda_libs.to_download(legacy), install, True)


def discussion():
    return Component("summary", "Discussion summary · Qwen3",
                     summary.RUNTIME.size + summary.MODEL.size, summary.installed,
                     lambda report, stop: summary.install(report, stop.is_set))


def options(allow_gpu=True):
    for key, title in ((BASE, "Live captions · Whisper Base"), (LARGE, "Immersion · Whisper Large V3")):
        info = get_model(key)
        if info:
            yield speech(info, title)
    gpu = nvidia_gpu() if allow_gpu else None
    if gpu and not too_old_for_gpu_support(gpu) and not cuda_libs.removal_scheduled():
        yield acceleration(gpu)
    yield discussion()


def space_warning(pending):
    """Estimate per-volume needs. Each downloader also checks actual sizes at transfer time."""
    required = {}
    try:
        for item in pending:
            if not item.size:
                continue
            target = models_dir() if item.key in (BASE, LARGE) else local_data_dir()
            drive = target.resolve().anchor
            amount = item.size
            if item.key == "cuda":
                parts = cuda_libs.to_download(wants_legacy_engine())
                amount = max((w.size for w, _, _ in parts), default=0)
                if any(w is not cuda_libs.LEGACY_ENGINE for w, _, _ in parts):
                    amount += cuda_libs.INSTALLED_SIZE
                if any(w is cuda_libs.LEGACY_ENGINE for w, _, _ in parts):
                    amount += cuda_libs.LEGACY_INSTALLED_SIZE
            elif "/" in item.key:
                amount *= 3  # compressed archive plus extraction
            required[drive] = required.get(drive, 0) + amount
        for drive, amount in required.items():
            free = shutil.disk_usage(drive).free
            need = amount + 300 * 1024**2
            if free < need:
                return f"Low space on {drive} · {free / 1e9:.1f} GB free, about {need / 1e9:.1f} GB needed."
    except OSError:
        return "Could not check free space. Check your download folders."
    return ""


def install_selected(items, stop, progress):
    pending = [item for item in items if not item.ready()]
    for index, item in enumerate(pending, 1):
        if stop.is_set():
            raise Cancelled()
        label = f"{index} of {len(pending)} · {item.title}"

        def report(percent, label=label):
            progress(label, min(100, max(0, percent)))

        try:
            report(0)
            item.install(report, stop)
            if not item.ready():
                raise RuntimeError("Installation could not be verified.")
            report(100)
        except (DownloadCancelled, cuda_libs.DownloadCancelled, Cancelled) as exc:
            raise Cancelled() from exc
        except Exception as exc:
            raise RuntimeError(f"{item.title} · {exc}") from exc
    if stop.is_set():
        raise Cancelled()
