"""Mute and replay precomputed captions against Qt's real media clock."""
from benchmark107 import prepare, fixtures, ROOT, SR
from pathlib import Path
import json, sys, wave
from collections import deque
from types import SimpleNamespace
import numpy as np

def main(folder, repeats=24):
    tmp=prepare()
    from PySide6.QtCore import QTimer,QUrl
    from PySide6.QtWidgets import QApplication
    from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
    from app.core.controller import CaptionController
    from app.audio.media import MediaSegment
    app=QApplication([])
    audio,refs=fixtures(ROOT/'dist/v0.10.6/ImmersionCaption/components/ja')['connected']
    row=json.loads((folder/'base/sync-connected-0.json').read_text('utf8'))
    import hashlib
    assert row['sha256']==hashlib.sha256(audio.tobytes()).hexdigest()
    duration=5
    path=Path(tmp.name)/'clock.wav'
    with wave.open(str(path),'wb') as wav:
        wav.setparams((1,2,SR,0,'NONE',''))
        wav.writeframes(np.pad((audio*32767).astype('<i2'),(0,SR*duration-len(audio))).tobytes()*repeats)
    player=QMediaPlayer()
    output=QAudioOutput()
    output.setMuted(True)
    player.setAudioOutput(output)
    player.setSource(QUrl.fromLocalFile(str(path)))
    line=MediaSegment(0)
    line.paused=False
    events=[]
    words=[]
    def final(text,start,end):
        events.append([start,player.position()/1000-start])
    obj=SimpleNamespace(_scheduled=deque(),_clock=QTimer(),_on_final=final)
    obj._clock.timeout.connect(lambda:CaptionController._present(obj))
    for n in range(repeats):
        for e in row['events']:
            start=n*duration+e['start']
            ev=SimpleNamespace(kind='final',text=e['text'],language=None,start=start,end=n*duration+e['end'])
            obj._scheduled.append((line,start,ev,None))
            for a,b,i,j in e['words']:
                for word,left,right in refs:
                    if word==e['text'][i:j]:
                        words.append([n*duration+a,n*duration+b,n*duration+left,None])
    def sample():
        pos=line.caption_position
        for w in words:
            if w[3] is None and w[0]<=pos<w[1]:
                w[3]=player.position()/1000-w[2]
    pump=QTimer()
    pump.timeout.connect(lambda:setattr(line,'caption_position',player.position()/1000))
    pump.start(35)
    tick=QTimer()
    tick.timeout.connect(sample)
    tick.start(40)
    player.mediaStatusChanged.connect(lambda state:app.quit() if state==QMediaPlayer.EndOfMedia else None)
    QTimer.singleShot(145000,app.quit)
    CaptionController._present(obj)
    player.play()
    app.exec()
    player.stop()
    player.setSource(QUrl())
    app.processEvents()
    assert len(events)==len(row['events'])*repeats,(len(events),player.errorString())
    data=dict(sentence_target_and_error=events,word_start_end_reference_error=words)
    (folder/'playback.json').write_text(json.dumps(data,indent=2),'utf8')
    print(len(events),len(words),flush=True)

if __name__=='__main__':
    main(Path(sys.argv[1]))
