"""Aggregate repeated paired measurements and check that both models saw identical audio."""
from pathlib import Path
from statistics import median
import json, sys
from report107 import read,ms


def compare(folder):
    output=['# v0.10.7 paired measurements','',
            '| Model | Path | Case | Edits / reference | Error rate | Work / audio | First draft ms | Final ASR ms | English ms | Dictionary ms |',
            '|---|---|---|---:|---:|---:|---:|---:|---:|---:|']
    checks={}
    notes=[]
    for model in ['base','large-v3']:
        base=folder/model
        rows=[read(f) for f in sorted(base.glob('*-*-*.json'))]
        hashes={(r['case'],r['mode'],r['run']):r['sha256'] for r in rows}
        if checks:
            assert hashes==checks, "Unpaired audio"
        checks=hashes
        for mode in ['live','sync','file']:
            selected=[r for r in rows if r['mode']==mode]
            for case in sorted(set(r['case'] for r in selected)):
                rr=[r for r in selected if r['case']==case]
                ev=[e for r in rr for e in r['events']]
                errors=sum(r['score']['edits'] for r in rr)
                total=sum(r['score']['chars'] for r in rr)
                rate=f'{100*errors/total:.1f}%' if total else '—'
                rtf=sum(r['work'] for r in rr)/sum(r['duration'] for r in rr)
                first=ms([r['drafts'][0]-r['refs'][0][1] for r in rr if r['drafts'] and r['refs']])
                metrics=' | '.join(ms([e[k] for e in ev if e[k]]) for k in ['asr','translation','lookup'])
                output.append(f'| {model} | {mode} | {case} | {errors} / {total} | {rate} | {rtf:.3f} | {first} | {metrics} |')
            if mode=='sync':
                needs=[(e['ready']-e['start']+.3,r['case']) for r in selected for e in r['events']]
                notes.append(f"- {model} had {sum(t>9 for t,_ in needs)} misses out of {len(needs)} captions. Maximum required delay was {max(needs)[0]:.2f} s on {max(needs)[1]}.")
    notes+=['','Timings are medians in milliseconds. Work / audio is processing seconds per second of audio. Each reference is counted once per replay. Overlap is scored against the foreground only. Silence has no denominator.']
    if (folder/'playback.json').exists():
        data=read(folder/'playback.json')
        times=[t for _,t in data['sentence_target_and_error']]
        errors=[abs(t) for *_,t in data['word_start_end_reference_error'] if t is not None]
        notes+=['','## Playback clock','',f'{len(times)} scheduled captions. Median lateness {ms(times)} ms, first six {ms(times[:6])} ms, last six {ms(times[-6:])} ms, maximum {max(times)*1000:.0f} ms. Median absolute simulated highlight error {ms(errors)} ms for {len(errors)} matched words.']
    if (folder/'timestamp_probe.json').exists():
        probe=read(folder/'timestamp_probe.json')
        notes+=['','## Large V3 fixed clips','', '| Expected | Timestamps off | Timestamps on |','|---|---|---|']
        for r in probe:
            notes.append(f"| {r['reference']} | {r['off']['text']} | {r['on']['text']} |")
    (folder/'comparison.md').write_text(chr(10).join(output+['']+notes),'utf8')


if __name__=='__main__':
    compare(Path(sys.argv[1]))
