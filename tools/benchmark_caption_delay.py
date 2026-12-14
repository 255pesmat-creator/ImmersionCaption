"""Offline replay of the 6.6s Japanese QA fixture with measured inference costs."""
import sys, time
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from app.asr import streaming
from app.asr.faster_whisper_backend import FasterWhisperBackend
from app.immersion.packs.ja.mix import analyze, mix
from faster_whisper.audio import decode_audio

a = decode_audio(sys.argv[1])
assert len(a) == 105600
x, y, z = np.split(a, [24800, 60800])
gap = np.zeros(16000, np.float32)
long = np.concatenate([z[:39000], y, x, a])
audio = np.concatenate([gap, x, gap, y, gap, z, gap, a, gap, long, gap, y, gap, a, gap] * 2)
print('duration', len(audio)/16000)
analyze('今日はいい天気ですね。')

def replay(limit, drafts):
    cfg = streaming.StreamingConfig(max_utterance=limit, partial_interval=.6 if drafts else float('inf'))
    s = streaming.StreamingTranscriber(b, language='ja', config=cfg)
    s.retain_final_audio = True
    offset = 0.
    def now():
        return time.perf_counter() + offset
    origin = now()
    pos = partial = 0
    busy = 0.
    need = []
    with patch.object(streaming, 'time', SimpleNamespace(monotonic=now)):
        while pos < len(audio):
            end = min(len(audio), max(pos+320, int((now()-origin)*16000)))
            offset += max(0., origin+end/16000-now())
            t = now()
            events = s.process(audio[pos:end], origin+end/16000)
            pos = end
            if pos == len(audio):
                events += s.flush()
            for e in events:
                if e.kind == 'partial':
                    partial += 1
                elif e.kind == 'final' and e.text:
                    en = b.transcribe(e.audio,'ja',None,True,True).text
                    mix(e.text, analyze(e.text), 25, english=en)
                    ready = now()-origin
                    need.append(ready-e.start+.3)
                    print(round(e.start,2),round(e.end,2),round(need[-1],2),e.text,en)
                else:
                    print('check',e.kind,e.start,e.end)
            busy += now()-t
    print('RESULT', model, limit, drafts, 'busy',round(busy,2),'partials',partial,'finals',len(need))
    for delay in (2,4,5,6,7,8,9,10,14,16):
        d = delay
        stops = 0
        for i,v in enumerate(need):
            if v>d:
                stops += int(i>0)
                d=v
        print(delay,'late',sum(v>delay for v in need),'stops',stops,'ending',round(d,2))

models = [('large-v3','cuda'),('base','cpu')]
cases = [(18,False),(5,False),(18,True)]
if len(sys.argv)>2:
    models = models[:1]
    cases = [(float(arg),False) for arg in sys.argv[2:]]
for model, device in models:
    b = FasterWhisperBackend()
    b.load(str(root/'models'/('Systran--faster-whisper-'+model)),device)
    for translate in (False,True):
        b.transcribe(a,'ja',None,True,translate)
    for limit, drafts in cases:
        replay(limit,drafts)
    b.unload()

