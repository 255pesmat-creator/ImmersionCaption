"""On-demand fallback for saved examples without matched English captions."""
from contextlib import closing
from app.core import saved


def pending(uid):
    with closing(saved.connect()) as db:
        row = db.execute("""SELECT id, entry_uid FROM examples WHERE entry_uid=?
            AND translation='' AND manual_translation=0 AND length(pcm)>0""", (uid,)).fetchone()
    return list(row) if row else None


def translate(job):
    from app.paths import config_file, default_models_dir, from_setting
    from app.native_packs import DEFAULT
    import json

    key, uid = job
    with closing(saved.connect()) as db:
        row = db.execute("""SELECT pcm, language FROM examples WHERE id=? AND entry_uid=?
            AND translation='' AND manual_translation=0""", (key, uid)).fetchone()
    if not row or not row['pcm']:
        return {}
    folder = default_models_dir()
    try:
        custom = json.loads(config_file().read_text('utf-8-sig'))['ASR']['ModelFolder']
        if custom:
            folder = from_setting(custom)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    path = folder / 'Systran--faster-whisper-base'
    if not (path / 'model.bin').is_file():
        return dict(notice='Saved without English · install Whisper Base in the desktop app')
    import numpy as np
    from app.asr.faster_whisper_backend import FasterWhisperBackend
    backend = FasterWhisperBackend('base')
    backend.load(str(path), 'cpu')
    audio = np.frombuffer(row['pcm'], dtype='<i2').astype(np.float32)/32768
    text = DEFAULT.translate(backend, audio, row['language']).strip()
    if not text:
        return dict(notice='Saved · no English translation returned')
    if saved.remember_translation(key, row['pcm'], text, uid=uid):
        return dict(notice='English translation added')
    return {}
