"""Compare the original paired corpus against the v0.10.8 replay."""
import sys
from pathlib import Path
from statistics import median
from report107 import read


def summarize(folder):
    out={}
    fixture={}
    for model in ['base','large-v3']:
        for mode in ['live','sync','file']:
            rows=[read(p) for p in sorted((folder/model).glob(mode+'-*.json'))]
            for r in rows:
                fixture[model,mode,r['case'],r['run']]=(r['sha256'],r['refs'])
            ev=[e for r in rows for e in r['events']]
            cost=[e['asr'] for e in ev]
            needs=[e['ready']-e['start']+.3 for e in ev]
            offsets=[abs(x) for r in rows if r['case'] in ('isolated','connected') for x in r['word_offsets']]
            key=model+' '+mode
            out[key]=dict(edits=sum(r['score']['edits'] for r in rows),
                          chars=sum(r['score']['chars'] for r in rows),
                          inserted=sum(r['score']['ins'] for r in rows),
                          closing=sum(r['hyp'].count('ご視聴ありがとうございました') for r in rows),
                          subscriptions=sum(r['hyp'].count('チャンネル登録') for r in rows),
                          work=sum(r['work'] for r in rows),
                          asr=median(cost)*1000,
                          exact=len(offsets),offset=median(offsets)*1000 if offsets else None,
                          dropped=sum(r['dropped'] for r in rows),
                          timed=sum(bool(e['words']) for e in ev),n=len(ev),
                          delay=max(needs),miss=sum(v>9 for v in needs))
    probe=read(folder/'timestamp_probe.json')
    out['probe']=dict(added=sum('ご視聴' in r['on']['text'] for r in probe),
                      errors=sum(r['on']['score']['edits'] for r in probe),
                      cost=median(r['on']['cost'] for r in probe)*1000,
                      agreement=sum(r['on']['text']==r['off']['text'] for r in probe))
    return fixture,out


def main(old,new):
    a,b=summarize(old),summarize(new)
    assert a[0]==b[0] and len(a[0])==84
    for k,v in a[1].items():
        w=b[1][k]
        print(k,' '.join(f'{field}={x:.3f}->{w[field]:.3f}' for field,x in v.items() if x is not None))
    import json
    (new/'delta.json').write_text(json.dumps(dict(baseline=a[1],current=b[1]),indent=2),'utf8')


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
