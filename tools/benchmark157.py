"""Offline subtitle timing comparison. Run with the path to Japanese recordings."""
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import soxr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.audio.pronunciation import library_clip
from app.core.subtitle_timing import estimate
from app.core.word_timing import align
from app.immersion.languages import MODULES

SR = 16000


def benchmark(folder):
    ja = MODULES["ja"]
    clips = []
    for word in "映画 学校 先生 駅 電車 大学 友達 日本語 時間 水 本 音楽 家族 電話 仕事 犬 車 東京 名前 天気".split():
        entry = ja.lookup(word, 0)
        if not entry or len(ja.hover_words(word)) != 1:
            continue
        audio = library_clip(folder, word, dict(entry.pronunciations)["Katakana"])
        if audio is None:
            continue
        x = soxr.resample(*audio, SR)
        voiced = np.flatnonzero(abs(x) > .007)
        clips.append((word, x[voiced[0]:voiced[-1]+1]))
    print("Native recordings", len(clips))
    assert len(clips) >= 4
    rng = np.random.default_rng(157)
    for label, pad, gap in [("tight", 0., 0.), ("padded", .5, 0.),
                            ("pauses", .45, .48), ("noise", .45, .25)]:
        errors = []
        elapsed = 0.
        for _ in range(40):
            parts = [np.zeros(int(SR*pad*rng.uniform(.3, 1.5)))]
            refs, words = [], []
            for index in rng.choice(len(clips), 4, replace=False):
                word, x = clips[index]
                pos = sum(map(len, parts))/SR
                refs.append((pos, pos+len(x)/SR))
                words.append(word)
                parts.extend([x, np.zeros(int(SR*gap*rng.uniform(.4, 1.6)))])
            parts[-1] = np.zeros(int(SR*pad*rng.uniform(.3, 1.5)))
            text = "、".join(words)
            x = np.concatenate(parts)
            if label == "noise":
                x += rng.normal(0, np.std(x)/np.sqrt(10), len(x))
            pcm = (np.clip(x, -1, 1)*32767).astype("<i2").tobytes()
            duration = len(x)/SR
            old = align(text, [(0, duration, text)], 0, duration, ja)
            t = perf_counter()
            new = align(text, estimate(text, pcm, duration, ja), 0, duration, ja)
            elapsed += perf_counter()-t
            assert len(old) == len(new) == len(refs)
            errors.append([np.abs(np.array(timing)[:,:2] - refs) for timing in (old, new)])
        means = np.mean(errors, axis=(0,2,3))*1000
        print(label, "mean boundary error ms (before, after)", means.round(1),
              "ms/cue", round(1000*elapsed/len(errors), 3))


if __name__ == "__main__":
    benchmark(Path(sys.argv[1]))
