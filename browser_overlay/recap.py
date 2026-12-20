"""Bounded recap requests for the browser. Never pass future cues to inference."""
from bisect import bisect_right
from threading import Event
from app.paths import study_dir
from app.summary.context import Snapshot, clean_text, brief, result_kind


def model_root():
    from app.summary import component
    default = component.folder()
    shared = study_dir() / "summary" / default.name
    return shared if component.installed(shared) else default


def prepare(model, position):
    from app.summary import component
    lines = model.lines
    end = bisect_right(lines, position, key=lambda line: line[0].start)
    heard = []
    size = 0
    for i in range(end-1, -1, -1):
        cue = lines[i][0]
        if cue.end > position:
            continue
        if heard and (len(heard) >= 10 or cue.end <= heard[0][2]-90):
            break
        text = clean_text(cue.text)[:900]
        if not any(c.isalnum() for c in text):
            continue
        if size + len(text) > 900:
            break
        heard.append((i,cue.start,cue.end,text))
        size += len(text)+1
    if not heard:
        return dict(kind='empty',text='Wait for the first caption to finish.')
    request = Snapshot(None,tuple(reversed(heard)))
    fallback = brief(request,{})
    if not component.installed(model_root()):
        return dict(kind='brief',text=fallback+' Install Discussion Summary in ImmersionCaption settings for full recaps.')
    return dict(recapJob=request.text, fallback=fallback)


def run(source):
    """Run in a dedicated native host so caption and dictionary requests stay responsive."""
    from app.native_packs import DEFAULT
    from app.summary.engine import Engine
    from dataclasses import replace
    engine = Engine(model_root())
    try:
        if not isinstance(source,str) or not 0 < len(source) <= 900:
            return dict(kind='brief')
        for pack in (DEFAULT,replace(DEFAULT,summary_instruction=DEFAULT.retry_instruction)):
            text,finish = engine.generate(source,pack,Event())
            if result_kind(source,text,finish)=='summary':
                return dict(kind='summary',text=text)
    except Exception:
        return dict(kind='brief')
    finally:
        engine.stop()
    return dict(kind='brief')
