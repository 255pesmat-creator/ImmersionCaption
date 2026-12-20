"""Compare timestamp settings on identical, fixed audio slices, without prompt history."""
from benchmark107 import ROOT, SR, fixtures, prepare, clock, patch, edits
import sys,json
from pathlib import Path


def main(folder):
    tmp=prepare()
    from app.asr import cuda_libs
    from app.asr.faster_whisper_backend import FasterWhisperBackend
    inputs=fixtures(ROOT/'dist/v0.10.6/ImmersionCaption/components/ja')
    b=FasterWhisperBackend()
    with patch.object(cuda_libs,'installed_dir',return_value=ROOT/'cuda'):
        b.load(str(ROOT/'models/Systran--faster-whisper-large-v3'),'cuda')
    rows=[]
    for name in ['isolated','clean','context','fast','connected']:
        x,refs=inputs[name]
        data=json.loads((folder/'large-v3'/f'sync-{name}-0.json').read_text('utf8'))
        for ev in data['events']:
            ref=''.join(t for t,a,d in refs if ev['start']<d and ev['end']>a)
            clip=x[round(SR*ev['start']):round(SR*ev['end'])]
            if not ref or not len(clip):
                continue
            record=dict(case=name,reference=ref)
            for enabled in (False,True):
                b.word_timestamps=enabled
                t=clock()
                result=b.transcribe(clip,'ja',None,True)
                record['on' if enabled else 'off']=dict(text=result.text,cost=clock()-t,
                    segments=result.segments,score=edits(ref,result.text))
            print(ref,record['off']['text'],'|',record['on']['text'],flush=True)
            rows.append(record)
    (folder/'timestamp_probe.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),'utf8')
    b.unload()
    tmp.cleanup()

if __name__=='__main__':
    main(Path(sys.argv[1]))
