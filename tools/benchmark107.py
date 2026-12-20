"""Developer-only offline benchmark. Run from the project venv. See BENCHMARKS.md."""
import argparse, hashlib, json, os, platform, subprocess, sys, tempfile, time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import psutil
import soxr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SR = 16000
clock = time.perf_counter
WORDS = [('映画','エイガ'), ('学校','ガッコウ'), ('先生','センセイ'), ('駅','エキ')]
SENTENCES = ['今日はいい天気ですね。', '明日は友達と映画を見に行きます。', '駅まで歩いて何分かかりますか。']
CONTEXT = [('電話をかける。','call'), ('眼鏡をかける。','wear'), ('鍵をかける。','lock')]


def fixtures(distribution):
    from app.audio.pronunciation import library_clip
    from app.immersion.packs.ja.pronunciation import synthesize
    kana = dict(zip(SENTENCES + [t for t,_ in CONTEXT], [
        "キョーワイーテンキデスネ","アシタワトモダチトエーガオミニイキマス",
        "エキマデアルイテナンプンカカリマスカ","デンワオカケル","メガネオカケル","カギオカケル"]))
    def say(text, speed=1.):
        x, rate = synthesize(distribution/'voice', text, kana[text], speed)
        return soxr.resample(x,rate,SR)
    groups = {}
    def add(group, pairs, gap=.85):
        chunks = [np.zeros(round(SR*.4),'f')]
        refs = []
        for text, audio in pairs:
            active = np.flatnonzero(abs(audio) > .007)
            audio = audio[active[0]:active[-1]+1]
            start = sum(map(len,chunks))/SR
            refs.append((text,start,start+len(audio)/SR))
            chunks.extend([audio,np.zeros(round(SR*gap),'f')])
        groups[group] = (np.concatenate(chunks),refs)
    native = []
    for word, reading in WORDS:
        x, rate = library_clip(distribution/'recordings',word,reading)
        native.append((word,soxr.resample(x,rate,SR)))
    add('isolated',native)
    add('connected',native,.14)
    clean = [(s,say(s)) for s in SENTENCES]
    add('clean',clean)
    add('fast',[(s,say(s,1.4)) for s in SENTENCES])
    add('context',[(s,say(s)) for s,_ in CONTEXT])
    add('continuous',clean*2,.12)
    x, refs = groups['clean']
    rng = np.random.default_rng(107)
    noise = rng.normal(0,np.std(x)/np.sqrt(10),x.size).astype('f')
    groups['noise'] = (x+noise,refs)
    groups['overlap'] = (x+.55*np.roll(x,SR),refs)
    groups['silence'] = (np.zeros(SR*15,'f'),[])
    return groups


def norm(text):
    return ''.join(c for c in text if c.isalnum())


def edits(ref, hyp):
    # Minimal character edit path, with substitutions preferred on ties.
    r,h = norm(ref),norm(hyp)
    row = [(j,0,j,0) for j in range(len(h)+1)]
    def step(t,k):
        return tuple(v+int(i==0 or i==k) for i,v in enumerate(t))
    for i,a in enumerate(r,1):
        new = [(i,0,0,i)]
        for j,b in enumerate(h,1):
            new.append(row[j-1] if a==b else min(step(row[j-1],1),step(new[-1],2),
                                                   step(row[j],3),key=lambda v:v[0]))
        row = new
    return dict(zip(('edits','sub','ins','delete'),row[-1]),chars=len(r))


def gpu():
    result = subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used,utilization.gpu',
                                      '--format=csv,noheader,nounits'],text=True)
    name,mem,util = result.splitlines()[0].split(',')
    return [name,int(mem),int(util)]


def prepare():
    tmp = tempfile.TemporaryDirectory()
    os.environ.update(ALC_DATA_DIR=tmp.name,QT_QPA_PLATFORM='offscreen',HF_HUB_OFFLINE='1')
    import shutil
    folder=Path(tmp.name)/'dictionaries'
    folder.mkdir()
    shutil.copyfile(ROOT/'dictionaries/jmdict.sqlite3',folder/'jmdict.sqlite3')
    return tmp




def replay(backend, mode, audio, refs, prompt):
    from app.asr import streaming
    from app.core.word_timing import align
    from app.immersion.languages import MODULES
    ja = MODULES['ja']
    sync = mode != 'live'
    backend.word_timestamps = sync
    config = streaming.StreamingConfig(max_utterance=7, partial_interval=float('inf'),
                                       max_lag=30 if mode=='file' else 11) if sync else None
    st = streaming.StreamingTranscriber(backend,language='ja',config=config,base_prompt=prompt)
    st.retain_final_audio = sync
    elapsed = shift = pos = dropped = 0
    events, drafts = [], []
    origin = clock()
    def now():
        return clock()+shift
    with patch.object(streaming,'time',SimpleNamespace(monotonic=now)):
        while pos < len(audio):
            end = min(len(audio), max(pos+320, int((now()-origin)*SR)))
            shift += max(0,origin+end/SR-now())
            start = clock()
            batch = st.process(audio[pos:end],origin+end/SR)
            pos = end
            if pos == len(audio):
                batch += st.flush()
            for e in batch:
                if e.kind=='dropped':
                    dropped += e.end
                elif e.text and e.kind=='partial':
                    drafts.append(now()-origin)
                elif e.text and e.kind=='final':
                    en, trans, lookup, words = '',0,0,()
                    if sync:
                        t = clock()
                        en = backend.transcribe(e.audio,'ja',None,True,True).text
                        trans = clock()-t
                        t = clock()
                        words = align(e.text,e.words,e.start,e.end,ja)
                        ja.render(e.text,ja.analyze(e.text),25,0,en,{},len(events)+1)
                        lookup = clock()-t
                    events.append(dict(start=e.start,end=e.end,text=e.text,en=en,asr=e.decode_time,
                                       translation=trans,lookup=lookup,ready=now()-origin,words=words))
            elapsed += clock()-start
    hyp = ''.join(e['text'] for e in events)
    ref = ''.join(t for t,_,_ in refs)
    offsets, onsets = [], []
    for word,a,b in refs:
        match = next((e for e in events if e['start']<b and e['end']>a and word in e['text']),None)
        if match:
            onsets.append(match['start']-a)
            for t,u,i,j in match['words']:
                if match['text'][i:j]==word:
                    offsets.append(t-a)
                    break
    return dict(duration=len(audio)/SR,sha256=hashlib.sha256(audio.tobytes()).hexdigest(),
                refs=refs,hyp=hyp,events=events,score=edits(ref,hyp),drafts=drafts,
                work=elapsed,dropped=dropped,word_offsets=offsets,segment_offsets=onsets)


def main():
    import threading
    parser = argparse.ArgumentParser()
    parser.add_argument('model', choices=['base','large-v3'])
    parser.add_argument('output', type=Path)
    parser.add_argument('--device',choices=['cpu','cuda'],default='cuda')
    parser.add_argument('--components',type=Path,default=ROOT/'dist/v0.10.6/ImmersionCaption/components/ja')
    parser.add_argument('--int8',action='store_true')
    parser.add_argument('--repeat',type=int,default=1)
    args=parser.parse_args()
    tmp=prepare()
    from app.asr import cuda_libs
    from app.asr.faster_whisper_backend import FasterWhisperBackend
    from app.models.catalog import get_model
    from app.immersion.languages import MODULES
    from app import __version__
    info=get_model('whisper-'+args.model)
    groups=fixtures(args.components)
    out=args.output/args.model
    out.mkdir(parents=True,exist_ok=False)
    def save(name,data):
        (out/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
    proc=psutil.Process()
    monitor=[]
    done=threading.Event()
    def sample():
        while not done.is_set():
            monitor.append([clock(),proc.memory_info().rss/2**20,proc.cpu_percent(),*(gpu()[1:] if args.device=='cuda' else [])])
            done.wait(.4)
    if args.int8 and args.device=='cuda':
        from app.asr import faster_whisper_backend
        faster_whisper_backend.cuda_compute_type=lambda: 'int8_float16'
    backend=FasterWhisperBackend()
    baseline=gpu() if args.device=='cuda' else None
    t=clock()
    with patch.object(cuda_libs,'installed_dir',return_value=ROOT/'cuda'):
        backend.load(str(ROOT/'models'/('Systran--faster-whisper-'+args.model)),args.device)
    load=clock()-t
    backend.transcribe(groups['clean'][0][:32000],'ja',None,True)
    MODULES['ja'].analyze(SENTENCES[0])
    meta=dict(version=__version__,suite='0.10.7',device=args.device,model=args.model,load=load,
              compute=backend.compute_type,baseline=baseline,os=platform.platform(),cpu=platform.processor(),
              ram_gib=psutil.virtual_memory().total/2**30)
    save('meta',meta)
    print(meta,flush=True)
    thread=threading.Thread(target=sample,daemon=True)
    thread.start()
    try:
        for mode in ('sync','live','file'):
            for name,(x,refs) in groups.items():
                if mode=='file' and name not in ('clean','continuous','isolated'):
                    continue
                for run in range(args.repeat):
                    row=replay(backend,mode,x,refs,info.initial_prompt)
                    row.update(mode=mode,case=name,run=run)
                    save(f'{mode}-{name}-{run}',row)
                    print(mode,name,round(row['work'],2),row['hyp'][:70],flush=True)
    finally:
        done.set()
        thread.join()
        save('samples',monitor)
        backend.unload()
        tmp.cleanup()


if __name__=='__main__':
    main()
