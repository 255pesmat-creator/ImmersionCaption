"""Start a single-video, disposable Brave session. No profile installation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QCoreApplication, QTimer
from .bridge import Overlay

ROOT = Path(__file__).resolve().parent
DIGEST = "edfc87dfbe26bbbc91a8d890b1549240cd666fc3c0e8e375d7dedfe774775242"


def prepare(folder, archive, video, bilingual, bridge):
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video):
        raise ValueError('Use a YouTube watch URL or video ID')
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError('Expected official asbplayer Chrome 1.25.0 CRX')
    ext, overlay = folder/'provider', folder/'overlay'
    with zipfile.ZipFile(archive) as z:
        z.extractall(ext)
    config = dict(webSocketClientEnabled=True,webSocketServerUrl=bridge.provider.url,
                  ankiConnectUrl='http://127.0.0.1:1',streamingDisplaySubtitles=False,
                  streamingAutoSync=True,streamingLastLanguagesSynced={'www.youtube.com':['ja','en'] if bilingual else ['ja']})
    with (ext/'background.js').open('a',encoding='utf8') as f:
        f.write('\n;chrome.storage.local.get("webSocketClientEnabled").then(v=>{if(!v.webSocketClientEnabled)chrome.storage.local.set('+json.dumps(config)+').then(()=>chrome.runtime.reload())});')
    overlay.mkdir()
    manifest=dict(manifest_version=3,name='ImmersionCaption',version='0.16.3',
                  background=dict(service_worker='worker.js'),
                  content_scripts=[dict(matches=['https://www.youtube.com/watch*'],js=['overlay.js'])])
    (overlay/'manifest.json').write_text(json.dumps(manifest))
    for name in ('worker.js','overlay.js'):
        prefix='const target='+json.dumps(video)+';\n'
        if name=='worker.js': prefix+='const endpoint='+json.dumps(bridge.url)+';\n'
        (overlay/name).write_text(prefix+(ROOT/name).read_text(encoding='utf-8-sig'),encoding='utf8')
    page=folder/'start.html'
    page.write_text('<p>Opening ImmersionCaption…</p><script>setTimeout(()=>location.replace("https://www.youtube.com/watch?v='+video+'"),5000)</script>',encoding='utf8')
    brave=Path(os.environ['ProgramFiles'])/'BraveSoftware/Brave-Browser/Application/brave.exe'
    return [str(brave),'--no-first-run','--no-default-browser-check','--user-data-dir='+str(folder/'profile'),
            '--load-extension='+str(ext)+','+str(overlay),page.as_uri()]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('video',nargs='?')
    parser.add_argument('--crx',required=True,type=Path)
    parser.add_argument('--bilingual',action='store_true')
    args=parser.parse_args()
    if not args.video:
        from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
        app=QApplication([])
        app.setQuitOnLastWindowClosed(False)
        args.video,ok=QInputDialog.getText(None,"ImmersionCaption · Brave","Japanese YouTube video URL or ID")
        if not ok or not args.video.strip(): return
        args.video=args.video.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}",parse_qs(urlparse(args.video).query).get("v",[args.video])[0]):
            if urlparse(args.video).hostname=="youtu.be":
                args.video=urlparse(args.video).path.strip("/")
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}",args.video):
                QMessageBox.warning(None,"ImmersionCaption","Use a YouTube watch link or video ID.")
                return
        option,ok=QInputDialog.getItem(None,"ImmersionCaption · Tracks","Select available captions",["Japanese","Japanese + English (requires both tracks)"],0,False)
        if not ok: return
        args.bilingual=option.startswith("Japanese +")
    else:
        app=QCoreApplication([])
    video=parse_qs(urlparse(args.video).query).get('v',[args.video])[0]
    bridge=Overlay(lambda event,*a: print(event,*a) if event in ('connected','cues','rpc-error') else None)
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            cmd=prepare(Path(tmp),args.crx,video,args.bilingual,bridge)
            proc=subprocess.Popen(cmd)
            timer=QTimer()
            timer.timeout.connect(lambda: app.quit() if proc.poll() is not None else None)
            timer.start(500)
            app.exec()
    finally:
        bridge.close()


if __name__=='__main__':
    main()
