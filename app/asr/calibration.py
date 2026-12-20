"""Model recommendations and offline, end-to-end phrase cost estimates."""
import math
import time

PRESETS = {
    "whisper-large-v3": "High accuracy",
    "whisper-medium": "Balanced",
    "whisper-small": "Compact",
    "whisper-base": "Lightweight",
}


def recommend(gpu, accelerated):
    if not gpu or not accelerated:
        return "whisper-base"
    available = min(gpu.total_mb, gpu.free_mb or gpu.total_mb)
    if available >= 5500 and gpu.compute_capability >= (7, 0):
        return "whisper-large-v3"
    if available >= 3200:
        return "whisper-medium"
    if available >= 1600:
        return "whisper-small"
    return "whisper-base"


def alternatives(model_id):
    ids = list(PRESETS)
    return ids[ids.index(model_id)+1:] if model_id in ids else []


def delay_for(seconds):
    # Seven seconds of speech, a 300 ms caption lead and scheduling margin.
    return max(9, math.ceil(7.5 + seconds))


def measure(backend):
    import numpy as np
    from ..immersion.languages import MODULES
    from ..config import native
    from ..paths import resource_dir
    # Synthetic speech, 16 kHz mono PCM. The package deliberately omits FFmpeg.
    sample = resource_dir() / "assets" / "calibration-ja.pcm"
    audio = np.frombuffer(sample.read_bytes(), dtype="<i2").astype(np.float32) / 32768
    if audio.size != 105600:
        raise ValueError("Incomplete calibration sample")
    start = time.perf_counter()
    text = backend.transcribe(audio, "ja", None, True).text
    asr = time.perf_counter() - start
    if not text:
        raise ValueError("Empty Japanese sample")
    start = time.perf_counter()
    en = native.translate(backend, audio, "ja")
    english = time.perf_counter() - start
    start = time.perf_counter()
    try:
        module = MODULES["ja"]  # bundled Japanese benchmark
        module.render(text, module.analyze(text), 25, 0, en, {}, 1)
        lookup = time.perf_counter() - start
    except (ImportError, RuntimeError, KeyError, OSError):
        lookup = None
    return dict(asr=round(asr, 3), english=round(english, 3) if en else None,
                lookup=round(lookup, 3) if lookup is not None else None)


def budget(result, english):
    if english and result["english"] is None:
        return None
    return delay_for(result["asr"] + (result["lookup"] or 0) + (result["english"] if english else 0))


def prepare_translations(mode, timings):
    """Automatic only precomputes hidden translations within the normal buffer."""
    if mode != "auto":
        return mode == "instant"
    if not timings:
        return False
    seconds = budget(timings, True)
    return seconds is not None and seconds <= 9


def calibrated_cost(backend, model_id, device, force=False):
    """Cache only timings, keyed by hardware and deployed inference engine."""
    import hashlib
    import json
    import os
    import tempfile
    import ctranslate2
    from ..paths import local_data_dir
    from .hardware import nvidia_gpu
    gpu = nvidia_gpu() if device == "cuda" else None
    from ..immersion.languages import MODULES
    from ..config import native
    key = (2, tuple(MODULES), model_id, device, backend.compute_type, ctranslate2.__version__,
           gpu.name if gpu else os.getenv("PROCESSOR_IDENTIFIER"), os.cpu_count())
    folder = local_data_dir() / "calibration"
    path = folder / (hashlib.sha256(repr(key).encode()).hexdigest() + ".json")
    if not force and path.is_file():
        try:
            result = json.loads(path.read_text(encoding="utf8"))
            if result["asr"] > 0 and all(v is None or 0 <= v < 600 for v in result.values()):
                budget(result, True)
                return result
        except (OSError, TypeError, KeyError, ValueError):
            pass
    result = measure(backend)
    try:
        folder.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=folder, delete=False) as f:
            json.dump(result, f)
        os.replace(f.name, path)
    except OSError:
        pass
    return result
