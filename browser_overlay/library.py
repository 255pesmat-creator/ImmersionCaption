"""Local-only Saved library commands. No Anki calls until the learner requests them."""
import hashlib
import json
from pathlib import Path
import sqlite3

from app.core import saved, anki_export as anki
from . import library_actions

PAGE = 32


def settings():
    return anki.settings(anki.settings_dir(), Path.home() / "Downloads")


def token(row):
    return hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest()[:24]


def public(row):
    return dict(row, ref=token(row))


def handle(req):
    action = req["library"]
    if action=="audio":
        return library_actions.audio(req)
    if action in ("preferences","preference","lookup"):
        return library_actions.preferences(req)
    if action=="decks":
        return dict(decks=anki.decks())
    cfg=settings()
    if action=="template":
        return library_actions.save_template(req, cfg)
    rows=[dict(row) for row in saved.items()]
    if action in ("list","select"):
        terms=req.get("query","").strip().casefold().split()
        if terms:
            rows=[r for r in rows if all(t in " ".join(v for k,v in r.items() if k!="entry_uid" and isinstance(v,str)).casefold() for t in terms)]
        if action=="select":
            return dict(refs=[[r["id"],token(r)] for r in rows])
        page=min(max(0,int(req.get("page",0))),max(0,(len(rows)-1)//PAGE))
        chunk=rows[page*PAGE:page*PAGE+PAGE]
        try:
            masks=library_actions.inline_options(chunk)
        except (OSError, sqlite3.Error, ValueError):
            masks=None
        return dict(total=len(rows),page=page,more=(page+1)*PAGE<len(rows),
                    masks=masks,packs=library_actions.pack_options(),
                    rows=[public(r) for r in chunk], deck=cfg["deck"], preset=cfg["preset"],
                    fields=anki.FIELDS, templates=cfg["templates"], folder=cfg["folder"],
                    defaults={name:anki.defaults(name) for name in anki.PRESETS})
    refs=req.get("refs",[])
    if not refs or not isinstance(refs,list):
        raise ValueError("Select at least one entry.")
    lookup={r["id"]:r for r in rows}
    selected=[]
    stale=[]
    for key,rev in refs:
        row=lookup.get(key)
        if not row or token(row)!=rev:
            stale.append(key)
            continue
        selected.append(row)
    if stale:
        return dict(stale=stale,error="Saved entries changed. Review and reselect the changed entries.")
    if action=="delete" and len(selected)==1:
        row=selected[0]
        saved.remove(row["id"], row=row)
        return dict(message="Removed from Saved. Anki cards were left unchanged.")
    if action in ("bounds","trim") and len(selected)==1:
        row=selected[0]
        if not row["word"] or not row["size"]:
            raise ValueError("Choose a word with a sentence recording.")
        clips=saved.export_audio(row, True, action=="bounds")
        pcm=clips["audio"]
        if action=="bounds":
            word=clips["word_audio"]
            start=pcm.find(word) if word else -1
            if start>=0 and start%2==0:
                return dict(start=start//2,end=(start+len(word))//2)
            return dict(start=0,end=min(len(pcm)//2,16000))
        start,end=req["start"],req["end"]
        if (type(start) is not int or type(end) is not int or not 0<=start<end<=len(pcm)//2
                or not 800<=end-start<=160000):
            raise ValueError("Choose between 0.05 and 10 seconds within this sentence.")
        saved.set_word_audio(row,pcm[start*2:end*2])
        return dict(message="Word audio saved. The sentence recording is unchanged.")
    if action=="edit" and len(selected)==1:
        row=selected[0]
        fields={k:req[k].strip() for k in ("meanings","translation","notes")}
        if any(len(v)>12000 for v in fields.values()):
            raise ValueError("Please shorten the edited text.")
        saved.edit(row,{**row,**fields})
        return dict(message="Changes saved.")
    layout=cfg["templates"][req["preset"]]
    if "layout" in req and req["layout"]!=layout:
        raise ValueError("The template changed. Refresh Saved and review the preview.")
    deck=req["deck"].strip()
    if not deck or len(deck)>255:
        raise ValueError("Choose a deck.")
    if action=="package":
        path=anki.package(selected,layout,deck,cfg["folder"])
        return dict(message=f"Exported {len(selected)} to {path}")
    if action=="send":
        added,skipped,reason=anki.send_many(selected,layout,deck)
        return dict(message=f"{added} sent · {skipped} skipped. {reason}".strip())
    raise ValueError("Unknown library action.")


def respond(req):
    try:
        result=handle(req)
        if len(json.dumps(result,ensure_ascii=False).encode())>950000:
            return dict(error="These results are too large. Narrow your search.")
        return result
    except (KeyError, TypeError, AttributeError):
        return dict(error="Check the card template and refresh Saved.")
    except (OSError,sqlite3.Error,ValueError,ImportError) as exc:
        return dict(error=str(exc)[:350])
