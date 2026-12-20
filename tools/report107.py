"""Produce an offline, auditable Markdown report for one benchmark directory."""
import json
from pathlib import Path
import sys
from statistics import mean,median

def read(path):
    return json.loads(path.read_text("utf8"))

def ms(values):
    return str(round(1000*median(values))) if values else "—"

def report(folder):
    meta = read(folder/'meta.json')
    rows = [read(f) for f in sorted(folder.glob('*-*-*.json'))]
    output = [f"## {meta['model']} · {meta['compute']} · {meta['device']}", "",
              f"Model load took {meta['load']:.2f} s. Measured {len(rows)} replays."]
    if meta['baseline']:
        output.append(f"GPU memory in use before loading was {meta['baseline'][1]} MiB.")
    if (folder/'samples.json').exists():
        samples = read(folder/'samples.json')[1:]
        if samples:
            output.append(f"Peak process RAM was {max(x[1] for x in samples):.0f} MiB. Mean CPU use was {mean(x[2] for x in samples)/100:.2f} logical cores.")
            if meta['baseline']:
                output.append(f"Mean system GPU use was {mean(x[4] for x in samples):.0f}%. Peak total GPU memory was {max(x[3] for x in samples)} MiB.")
    else:
        output.append("Incomplete run. Resource sampling did not finish.")
    for mode in ['live','sync','file']:
        subset=[r for r in rows if r['mode']==mode]
        if not subset:
            continue
        output += ['',f"### {mode.title()} replay",'',
                   '| Case | Errors / chars | Sub / ins / del | Work / audio | Final ASR ms | English ms | First draft ms | Ready after end ms |',
                   '|---|---:|---:|---:|---:|---:|---:|---:|']
        for r in subset:
            e=r['events']
            s=r['score']
            first=ms([r['drafts'][0]-r['refs'][0][1]]) if r['drafts'] and r['refs'] else '—'
            output.append(f"| {r['case']} | {s['edits']} / {s['chars']} | {s['sub']} / {s['ins']} / {s['delete']} | {r['work']/r['duration']:.3f} | {ms([x['asr'] for x in e])} | {ms([x['translation'] for x in e if x['translation']])} | {first} | {ms([x['ready']-x['end'] for x in e])} |")
        events=[e for r in subset for e in r['events']]
        offsets=[abs(x) for r in subset if r['case'] in ('connected','isolated') for x in r['word_offsets']]
        output += ['',f"Audio dropped by the streaming engine totaled {sum(r['dropped'] for r in subset):.2f} s."]
        if mode=='sync' and events:
            needs=[x['ready']-x['start']+.3 for x in events]
            output.append(f"Peak modeled delay needed for a 300 ms lead was {max(needs):.2f} s. {sum(v>9 for v in needs)} of {len(needs)} captions missed the 9 s budget.")
            output.append(f"Median absolute word onset error was {ms(offsets)} ms across {len(offsets)} exact native word matches.")
        output+=['','| Input | Recognized | English |','|---|---|---|']
        for r in subset:
            output.append('| '+' | '.join(v.replace('|','/').replace(chr(10),' ') for v in
                           (''.join(x[0] for x in r['refs']) or '(silence)',r['hyp'],' '.join(e['en'] for e in r['events'])))+' |')
    return chr(10).join(output)


if __name__=='__main__':
    for name in sys.argv[1:]:
        folder=Path(name)
        (folder/'report.md').write_text(report(folder),'utf8')
