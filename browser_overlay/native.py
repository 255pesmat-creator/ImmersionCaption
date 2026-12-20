import sys, json, struct, os, sqlite3
from pathlib import Path

def send(**value):
    data=json.dumps(value,ensure_ascii=False).encode()
    sys.stdout.buffer.write(struct.pack('<I',len(data))+data)
    sys.stdout.buffer.flush()

def save_notice(model, i, density, req):
    return save_result(model, i, density, req)[0]


def save_result(model, i, density, req):
    import base64
    pcm = b""
    encoded = req.get("pcm")
    if isinstance(encoded, str) and len(encoded) <= 853336:
        cue = model.lines[i][0]
        try:
            raw = base64.b64decode(encoded, validate=True)
            if 0 < len(raw) <= 640000 and len(raw) == 2 * round((cue.end - cue.start) * 16000):
                pcm = raw
        except ValueError:
            pass
    attach = req.get("attach") is True
    ticket = (req.get("captureId"), i, req["save"])
    uid = model.pending_audio.pop(ticket, None) if attach else None
    if attach and (not pcm or not uid):
        return "Sentence audio skipped · incomplete or expired capture", None
    changed, uid = model.save_record(i, density, req["save"], pcm, uid)
    if attach:
        return ("Sentence audio added" if changed else "No audio changes"), uid
    status = "Saved" if changed else "Already saved"
    if req.get("textOnly"):
        return status + " · " + str(req["textOnly"])[:100], uid
    if req.get("waiting"):
        if len(model.pending_audio) >= 16:
            model.pending_audio.pop(next(iter(model.pending_audio)))
        # Earlier overlays have no serial. Ambiguous requests must fail closed.
        model.pending_audio[ticket] = uid if ticket not in model.pending_audio else None
        return status + " · play to the end of this caption to finish audio", None
    if "pcm" in req and not pcm:
        return status + " · audio unavailable, replay the sentence to retry", uid
    return status + (" with audio" if pcm and changed else ""), uid


def main():
    if os.name=='nt':
        import msvcrt
        for s in (sys.stdin,sys.stdout): msvcrt.setmode(s.fileno(),os.O_BINARY)
    from .recap import prepare, run
    model=None
    while header:=sys.stdin.buffer.read(4):
        size,=struct.unpack('<I',header)
        if size>8*1024*1024: return
        req=json.loads(sys.stdin.buffer.read(size))
        if req.get("checkSetup") is True:
            from app import __version__
            from app.immersion.languages import MODULES
            send(helperVersion=__version__, japanese="ja" in MODULES)
            continue
        if req.get("clientVersion"):
            from app.browser_host import record_contact
            record_contact(req["clientVersion"])
        if 'translateSaved' in req:
            from .saved_translation import translate
            try:
                send(**translate(req['translateSaved']))
            except Exception:
                send(notice='Saved · English translation unavailable')
            return
        if 'library' in req:
            from .library import respond
            send(**respond(req))
            continue
        if 'recapJob' in req:
            send(**run(req['recapJob']))
            return
        if 'rows' in req:
            from .model import Captions
            from app.core.word_preferences import WordStore
            store=WordStore()
            rows=req['rows']
            if len(rows)>30000: return
            from app.immersion.languages import MODULES
            if "ja" not in MODULES:
                send(notice="Install Japanese in ImmersionCaption Settings > Pack downloads, then reload YouTube.")
                continue
            model=Captions(rows,store)
            send(version=1,times=[[c.start,c.end] for c,_,_ in model.lines])
        elif model and req.get('version')==1:
            if 'recapAt' in req:
                send(recapId=req['recapId'],**prepare(model,req['recapAt']))
                continue
            if req.get('poll'):
                try: send(changed=model.refresh())
                except sqlite3.Error: send(changed=False)
                continue
            i,d=req['index'],req['density']
            if not (type(i)==type(d)==int and 0<=i<len(model.lines) and 0<=d<=100):continue
            if type(req.get('listen')) is int:
                from .voice import sample
                try:
                    entry=model.definition(i,d,req['listen'])
                    send(audio=req['listen'],index=i,request=req['request'],**sample(model.pack,entry))
                except Exception:
                    send(audio=req['listen'],index=i,request=req.get('request'),error='No audio available. Check voice settings and installed packs.')
            elif 'action' in req:
                try:
                    mask=model.change(i,d,req['offset'],req['action'],req['checked'])
                    send(edited=True,mask=mask,index=i,offset=req['offset'])
                except (KeyError,ValueError,sqlite3.Error):
                    send(notice='Could not update preferences')
            elif type(req.get('save'))==int:
                try:
                    notice, uid = save_result(model, i, d, req)
                except Exception:
                    send(notice='Could not save')
                    continue
                job = None
                if uid and not model.lines[i][1]:
                    from .saved_translation import pending
                    try:
                        job = pending(uid)
                    except (sqlite3.Error, ValueError):
                        pass
                send(notice=notice, translateSaved=job)
            else: send(index=i,density=d,version=1,**model.render(i,d))

if __name__=='__main__': main()
