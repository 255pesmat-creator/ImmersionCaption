"""Resolve short word samples on demand. Playback stays in the requesting tab."""
import base64
import json
from app.paths import config_file, shared_library, _roaming_app_data


def sample(pack, entry):
    import numpy as np
    from app.audio.pronunciation import resolve_sample
    path = _roaming_app_data() / "config.json" if shared_library() else config_file()
    try:
        config = json.loads(path.read_text(encoding="utf-8-sig"))
        settings = config.get("Immersion", {}).get("Pronunciation", {}).get(pack.code, {})
    except (OSError, ValueError):
        settings = {}
    if not settings.get("enabled", True):
        return dict(error="Enable pronunciation in desktop settings.")
    (audio, rate), source = resolve_sample(pack.pronunciation, entry, settings)
    if len(audio) > rate*10 or not len(audio):
        raise ValueError("Invalid clip length")
    if rate > 24000:
        import soxr
        audio = soxr.resample(audio, rate, 24000)
        rate = 24000
    volume = max(0, min(100, int(settings.get("volume",65)))) / 100
    pcm = (np.clip(audio, -1, 1)*volume*32767).astype("<i2")
    if source=="Synthesized" and pack.code=="ja":
        source="Mei"
    return dict(source=source,rate=int(rate),pcm=base64.b64encode(pcm.tobytes()).decode("ascii"))
