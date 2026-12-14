"""Short, explicit pronunciation requests. No persistent audio stream or disk cache."""
from functools import lru_cache
from threading import Lock
import wave

from ..immersion.pack_store import component_folder
from ..paths import local_data_dir

_busy = Lock()
MISSING_VOICE = "Enable or install the voice in Settings → Languages."


def recording_path(code, word, reading):
    filename = f"{word} [{reading}].wav"
    if len(filename) > 120 or any(c in filename for c in '/\\:*?"<>|') or not filename.isprintable():
        return None
    return local_data_dir() / "recordings" / code / filename


def recording(path):
    import numpy as np
    with wave.open(str(path), "rb") as src:
        rate, channels = src.getframerate(), src.getnchannels()
        if (not 8000 <= rate <= 96000 or channels not in (1, 2) or src.getsampwidth() != 2
                or not 0 < src.getnframes() <= rate * 10):
            raise ValueError("Use a short 16-bit PCM WAV recording.")
        data = np.frombuffer(src.readframes(src.getnframes()), dtype="<i2")
        return data.reshape(-1, channels).mean(axis=1, dtype=np.float32) / 32768, rate


@lru_cache(maxsize=12)
def generated(provider, folder, word, reading, speed):
    return provider.synthesize(folder, word, reading, speed)


def sample(provider, entry, settings):
    reading = provider.reading(entry)
    if not reading:
        raise ValueError("No pronunciation available.")
    path = recording_path(entry.language, entry.word, reading)
    if settings.get("recordings", True) and path and path.is_file():
        return recording(path)
    if settings.get("recordings", True) and path:
        library = component_folder(entry.language, "recordings")
        if library and (library / path.name).is_file():
            return recording(library / path.name)
    folder = component_folder(entry.language, provider.component)
    if folder is None:
        raise ValueError(MISSING_VOICE)
    return generated(provider, folder, entry.word, reading, .75 if settings.get("slow") else 1.0)


def output_device(api, output):
    import pyaudiowpatch as pa
    host = api.get_host_api_info_by_type(pa.paWASAPI)
    choices = [d for d in api.get_device_info_generator()
               if d["hostApi"] == host["index"] and d["maxOutputChannels"] > 0
               and not d.get("isLoopbackDevice") and "cable" not in d["name"].lower()
               and "vb-audio" not in d["name"].lower()
               and (d["name"] == output if output else d["index"] == host["defaultOutputDevice"])]
    if len(choices) != 1:
        raise ValueError("Select connected headphones or speakers in Audio.")
    return choices[0]


def play(provider, entry, settings, output):
    import numpy as np
    import pyaudiowpatch as pa
    import soxr
    from .devices import _pa_lock
    if not _busy.acquire(False):
        return
    try:
        audio, rate = sample(provider, entry, settings)
        volume = max(0, min(100, int(settings.get("volume", 65))))
        with _pa_lock:
            api = pa.PyAudio()
        stream = None
        try:
            device = output_device(api, output)
            target = int(device["defaultSampleRate"])
            if rate != target:
                audio = soxr.resample(audio, rate, target)
            channels = min(2, int(device["maxOutputChannels"]))
            data = np.repeat(np.clip(audio * (volume / 100), -1, 1), channels).astype("float32")
            with _pa_lock:
                stream = api.open(format=pa.paFloat32, channels=channels, rate=target, output=True,
                                  output_device_index=device["index"])
            stream.write(data.tobytes())
            stream.stop_stream()
        finally:
            with _pa_lock:
                if stream:
                    stream.close()
                api.terminate()
    finally:
        _busy.release()
