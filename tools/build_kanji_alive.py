"""Build the optional Kanji alive library with Python 3.12 and the project's build dependencies."""
import audioop
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import sys
from zipfile import ZipFile

import av
import numpy as np
import soxr

RATE = 24000
INDEX_HASH = "7b463876a0837bfb1f754a4e1bec43617b62f92b9839bbdf060d6ad0d8dbaf65"
AUDIO_HASH = "b3ee4c740d73fa3e97bef85fe3346b30687699e97d36868d5939b6f4ee6338ef"
NOTICE = """Japanese example recordings and word index by Kanji alive
https://kanjialive.com/
https://github.com/kanjialive/kanji-data-media/tree/e1e24d39fc43e839948a8c7e99743b0994dedad5
https://media.kanjialive.com/examples_audio/audio-opus.zip
Creative Commons Attribution 4.0 International
https://creativecommons.org/licenses/by/4.0/

This local adaptation selects one clip per spelling and reading. It omits ambiguous
entries, trims silence, normalizes peak levels and converts to 24 kHz mono IMA ADPCM.
Original clip names are stored in the index. No endorsement is implied.
"""


def encode(data):
    with av.open(io.BytesIO(data), format="ogg") as stream:
        frames = [f.to_ndarray().mean(axis=0) for f in stream.decode(audio=0)]
        if not frames or stream.streams.audio[0].channels not in (1, 2):
            return None
        signal = np.concatenate(frames)
        if not 4800 <= len(signal) <= 480000:
            return None
        signal = soxr.resample(signal, 48000, RATE)
    peak = np.max(np.abs(signal))
    if not np.isfinite(peak) or peak < .001:
        return None
    signal *= .78 / peak
    active = np.flatnonzero(np.abs(signal) > .007)
    signal = signal[max(0, active[0]-RATE//12):active[-1]+RATE//7]
    pcm = np.rint(signal * 32767).astype("<i2").tobytes()
    return audioop.lin2adpcm(pcm, 2, None)[0]


def build(index, archive, output):
    for path, expected in ((index, INDEX_HASH), (archive, AUDIO_HASH)):
        with path.open("rb") as src:
            if hashlib.file_digest(src, "sha256").hexdigest() != expected:
                raise ValueError(f"Unexpected Kanji alive input: {path}")
    output.mkdir(parents=True, exist_ok=True)
    target = output/"recordings.sqlite3"
    stage = output/"recordings.partial"
    if stage.exists():
        raise FileExistsError(stage)
    seen = set()
    db = sqlite3.connect(stage)
    try:
        db.execute("CREATE TABLE clips(word TEXT, reading TEXT, source TEXT, audio BLOB, PRIMARY KEY(word, reading)) WITHOUT ROWID")
        db.execute("PRAGMA user_version=1")
        with ZipFile(archive) as z, index.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                for i, (label, *_) in enumerate(json.loads(row["examples"])):
                    match = re.fullmatch(r"\*?([^（） /]+)（([ぁ-ゖァ-ヴー]+)）", label)
                    if not match:
                        continue
                    word, reading = match.groups()
                    kana = "".join(chr(ord(c)+96) if "ぁ" <= c <= "ゖ" else c for c in reading)
                    if (word, kana) in seen:
                        continue
                    key = f"{row['kname']}_06_{chr(97+i)}.opus"
                    audio = encode(z.read("audio-opus/" + key))
                    if audio:
                        db.execute("INSERT INTO clips VALUES (?,?,?,?)", (word, kana, key, audio))
                        seen.add((word, kana))
                        if len(seen) % 1000 == 0:
                            print(len(seen), flush=True)
        import gzip
        # Compact lookup table for direct installation from the publisher's Opus ZIP.
        rows = db.execute("SELECT word, reading, source FROM clips ORDER BY word, reading").fetchall()
        index_path = Path(__file__).resolve().parents[1]/"app/assets/kanji_alive.json.gz"
        index_path.write_bytes(gzip.compress(json.dumps(rows, ensure_ascii=False).encode(), mtime=0))
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",) or len(seen)<8000:
            raise ValueError("Incomplete audio library")
    finally:
        db.close()
    (output/"CREDITS.txt").write_text(NOTICE, "utf8")
    stage.replace(target)
    print(len(seen), "unique clips", target.stat().st_size, "bytes")


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
