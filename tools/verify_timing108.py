"""Check fixed inputs, retained timings and a genuinely spoken Japanese closing phrase."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
import numpy as np
import soxr
from benchmark107 import ROOT, SR, fixtures, prepare, patch, norm
from report107 import read


def main(folder):
    baseline = ROOT/'benchmarks/v0.10.7'
    tmp = prepare()
    from app.asr import cuda_libs
    from app.asr.faster_whisper_backend import FasterWhisperBackend
    from app.immersion.packs.ja.pronunciation import synthesize
    from app.immersion.languages import MODULES
    from app.core.word_timing import align
    from app.asr.filters import HallucinationFilter
    components = ROOT/'dist/v0.10.6/ImmersionCaption/components/ja'
    inputs = fixtures(components)
    before = read(baseline/'timestamp_probe.json')
    after = read(folder/'timestamp_probe.json')
    assert len(before)==len(after)==14
    for a,b in zip(before,after):
        assert (a['case'],a['reference'])==(b['case'],b['reference'])
    for case in set(row['case'] for row in before):
        path = f'large-v3/sync-{case}-0.json'
        old,new = read(baseline/path),read(folder/path)
        assert new['sha256']==old['sha256']==hashlib.sha256(inputs[case][0].tobytes()).hexdigest()
        assert [(e['start'],e['end']) for e in old['events']]==[(e['start'],e['end']) for e in new['events']]
    backend=FasterWhisperBackend()
    with patch.object(cuda_libs,'installed_dir',return_value=ROOT/'cuda'):
        backend.load(str(ROOT/'models/Systran--faster-whisper-large-v3'),'cuda')
    text='ご視聴ありがとうございました'
    clip, rate = synthesize(components/'voice', text, 'ゴシチョーアリガトーゴザイマシタ',1.)
    audio=np.pad(soxr.resample(clip,rate,SR),(3200,4800))
    result={}
    for enabled in (False,True):
        backend.word_timestamps=enabled
        tr=backend.transcribe(audio,'ja',None,True)
        assert norm(HallucinationFilter().clean(tr,len(audio)/SR,True))==text
        words=align(tr.text,tr.words,0,len(audio)/SR,MODULES['ja'])
        result['on' if enabled else 'off']=dict(text=tr.text,words=words,confidence=tr.avg_logprob,no_speech=tr.no_speech_prob,duration=len(audio)/SR)
    backend.unload()
    tmp.cleanup()
    print(result)
    (folder/'spoken_closing.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
    assert norm(result['on']['text'])==text and result['on']['words']


if __name__=='__main__':
    main(Path(sys.argv[1]))
