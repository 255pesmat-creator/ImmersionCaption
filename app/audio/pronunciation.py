"""Short, explicit pronunciation requests. No persistent audio stream or disk cache."""
from functools import lru_cache
from threading import Lock
import wave
import sqlite3
import logging
from contextlib import closing

from ..immersion.pack_store import component_folder
from ..paths import local_data_dir, study_dir

_busy = Lock()
MISSING_VOICE = "Enable or install the voice in Settings → Languages."


def recording_path(code, word, reading):
    filename = f"{word} [{reading}].wav"
    if len(filename) > 120 or any(c in filename for c in '/\\:*?"<>|') or not filename.isprintable():
        return None
    shared = study_dir() / "recordings" / code / filename
    return shared if shared.is_file() else local_data_dir() / "recordings" / code / filename


def recording(path):
    import numpy as np
    with wave.open(str(path), "rb") as src:
        rate, channels = src.getframerate(), src.getnchannels()
        if (not 8000 <= rate <= 96000 or channels not in (1, 2) or src.getsampwidth() != 2
                or not 0 < src.getnframes() <= rate * 10):
            raise ValueError("Use a short 16-bit PCM WAV recording.")
        data = np.frombuffer(src.readframes(src.getnframes()), dtype="<i2")
        if data.size != src.getnframes() * channels:
            raise ValueError("Incomplete WAV file")
        return data.reshape(-1, channels).mean(axis=1, dtype=np.float32) / 32768, rate


@lru_cache(maxsize=12)
def generated(provider, folder, word, reading, speed):
    return provider.synthesize(folder, word, reading, speed)


def library_clip(folder, word, reading, alternatives=(), reasons=None):
    """Fetch one exact word and reading. No open database between requests."""
    import numpy as np
    database = folder / "recordings.sqlite3"
    if not database.is_file():
        return None
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (1, 2):
            raise ValueError("Unsupported recording format")
        def lookup(spelling):
            return db.execute("SELECT audio FROM clips WHERE word=? AND reading=? AND length(audio) BETWEEN 1 AND 120000",
                              (spelling, reading)).fetchone()
        row = lookup(word)
        if not row:
            for spelling in alternatives:
                row = lookup(spelling)
                if row:
                    break
        if not row:
            if reasons is not None:
                other = db.execute("SELECT reading FROM clips WHERE word=? LIMIT 1", (word,)).fetchone()
                reasons.append(f"Recorded reading {other[0]} differs from {reading}." if other
                               else f"No native clip for {word} ({reading}).")
            return None
    if version == 2:
        import io
        import soundfile
        with soundfile.SoundFile(io.BytesIO(row[0])) as src:
            rate = src.samplerate
            if not 8000 <= rate <= 48000 or src.channels not in (1, 2) or not 0 < len(src) <= rate * 10:
                raise ValueError("Invalid native clip")
            audio = src.read(dtype="float32", always_2d=True).mean(axis=1)
        peak = np.max(np.abs(audio), initial=0)
        if not np.isfinite(peak) or peak < .001:
            raise ValueError("Silent recording")
        audio *= .78 / peak
        active = np.flatnonzero(np.abs(audio) > .007)
        return audio[max(0, active[0]-rate//12):active[-1]+rate//7], rate
    import audioop
    pcm, _ = audioop.adpcm2lin(row[0], 2, None)
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768, 24000


def resolve_sample(provider, entry, settings, reasons=None):
    reading = provider.reading(entry)
    if not reading:
        raise ValueError("No pronunciation available.")
    path = recording_path(entry.language, entry.word, reading)
    if settings.get("recordings", True) and path and path.is_file():
        try:
            return recording(path), "Personal"
        except (OSError, ValueError, wave.Error, EOFError):
            logging.getLogger(__name__).warning("Skipping unreadable personal recording")
    if settings.get("native", True):
        library = component_folder(entry.language, "recordings")
        if library:
            try:
                if path and (library / path.name).is_file():
                    return recording(library / path.name), "Native"
                aliases = getattr(provider, "__dict__", {}).get("recording_spellings")
                alternatives = aliases(entry, reading) if callable(aliases) else ()
                clip = library_clip(library, entry.word, reading, alternatives, reasons)
                if clip is not None:
                    return clip, "Native"
            except (OSError, sqlite3.Error, ImportError, RuntimeError, ValueError, wave.Error, EOFError):
                logging.getLogger(__name__).warning("Skipping unreadable pronunciation library", exc_info=True)
                if reasons is not None:
                    reasons.append("Native recording could not be read.")
        elif reasons is not None:
            reasons.append("Native recordings are missing or disabled in Languages.")
    elif reasons is not None:
        reasons.append("Native playback is off in Pronunciation.")
    folder = component_folder(entry.language, provider.component)
    if folder is None:
        raise ValueError(MISSING_VOICE)
    return generated(provider, folder, entry.word, reading, .75 if settings.get("slow") else 1.0), "Synthesized"


def sample(provider, entry, settings):
    return resolve_sample(provider, entry, settings)[0]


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


def play(provider, entry, settings, output, reasons=None):
    import numpy as np
    import pyaudiowpatch as pa
    import soxr
    from .devices import _pa_lock
    if not _busy.acquire(False):
        return
    try:
        (audio, rate), source = resolve_sample(provider, entry, settings, reasons)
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
            return source
        finally:
            with _pa_lock:
                if stream:
                    stream.close()
                api.terminate()
    finally:
        _busy.release()
