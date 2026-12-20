"""Use ImmersionCaption's existing pack and timed subtitle matcher."""
from functools import lru_cache
from app.core.subtitles import Cue, SubtitleSession, Tracks, clean
from app.immersion.languages import MODULES, lookup_word


class Captions:
    def __init__(self, rows, store=None):
        self.store = store
        self.pack = MODULES["ja"]
        groups = {0: [], 1: []}
        self.segments = {}
        for row in rows:
            value = clean(row["text"])
            if value and row["track"] in groups and 0 <= row["start"] < row["end"]:
                cue = Cue(row["start"]/1000, row["end"]/1000, value)
                groups[row["track"]].append(cue)
                if not row["track"] and row.get("segments"):
                    self.segments[(cue.start, value)] = row["segments"]
        source, translated = (tuple(sorted(g, key=lambda c: c.start)) for g in groups.values())
        session = SubtitleSession(Tracks("ja", source, translated), 0)
        self.lines = []
        self.pending_audio = {}
        for i, cue in enumerate(source):
            if i+1 < len(source) and cue.start < source[i+1].start < cue.end:
                cue = Cue(cue.start, source[i+1].start, cue.text)
            english = session.match(cue.start, cue.end)
            self.lines.append((cue, english, session.context))
        self.render = lru_cache(maxsize=32)(self._render)

    def definition(self,index,density,offset):
        cue, english, context = self.lines[index]
        if not any(t["offset"]==offset and t["word"] for t in self.render(index,density)["tokens"]):
            raise ValueError("Unknown word")
        entry=lookup_word(self.pack,cue.text,offset,translation=context)
        if not entry: raise ValueError("Missing definition")
        return entry

    def save_word(self,index,density,offset,pcm=b""):
        return self.save_record(index,density,offset,pcm)[0]

    def save_record(self,index,density,offset,pcm=b"",uid=None):
        from app.core.saved import Example, save_with_identity, attach_sentence, extract_clips, timed_example
        cue, english, _ = self.lines[index]
        entry = self.definition(index,density,offset)
        segments = self.segments.get((cue.start, cue.text), ())
        duration = len(pcm)/32000
        words = []
        if len(segments) > 1 and clean("".join(s[1] for s in segments)) == cue.text:
            ends = [s[0]/1000 for s in segments[1:]] + [duration]
            if all(0 <= s[0]/1000 < end <= duration for s, end in zip(segments, ends)):
                words = [(s[0]/1000, end, s[1]) for s, end in zip(segments, ends)]
        example = timed_example(Example(cue.text, self.pack.code, english, pcm), self.pack, words)
        if uid is not None:
            changed = attach_sentence(entry.language, entry.word, cue.text,
                                      *extract_clips(example, entry), uid=uid)
            return changed, uid
        return save_with_identity(example, entry, audio=bool(pcm))

    def refresh(self):
        if self.store and self.store.refresh():
            self.render.cache_clear()
            return True
        return False

    def change(self,index,density,offset,action,checked):
        token = next((t for t in self.render(index,density)["tokens"] if t["offset"]==offset),None)
        if not token or not token["key"] or action not in (1,2,4) or type(checked) is not bool:
            raise ValueError("Invalid word preference")
        self.store.update(self.pack.code,token["key"],action if checked else 0,2 if action==2 else 5)
        self.render.cache_clear()
        return self.store.words.get(self.pack.code,{}).get(token["key"],0)

    def _render(self, index, density):
        cue, english, context = self.lines[index]
        text, pack = cue.text, self.pack
        flags = self.store.words.get(pack.code,{}) if self.store else {}
        entries = [e for e in pack.analyze(text) if not flags.get(pack.word_key(e.token),0) & 1]
        preferred = {k for k,v in flags.items() if v & 4}
        line = pack.render(text, entries, density, 0, context, {}, index+1, preferred=preferred)
        replacements = {p.token.start:(p, line[a:b]) for p,(a,b) in
                        zip(getattr(line,"picks",()), getattr(line,"spans",()))}
        from app.core.subtitle_timing import timing_units
        weights = timing_units(text, pack)
        readings = [(a,b,label) for a,b,label,keys in pack.annotated_words(text,"Hiragana")
                    if not any(flags.get(k,0) & 2 for k in keys)]
        variant = getattr(pack, "caption_variant", None)
        replacements_latin = variant.spans(text) if variant else ()
        tokens = []
        words = dict(pack.hover_words(text))
        i = 0
        while i < len(text):
            pick, label = replacements.get(i, (None, None))
            end = pick.token.end if pick else words.get(i, i+1)
            end = min(len(text), max(i+1, end))
            definition = lookup_word(pack,text,i,pick,translation=context) if pick or i in words else None
            parts = []
            cursor = i
            for a,b,reading in readings:
                if cursor <= a < b <= end:
                    if cursor < a: parts.append([text[cursor:a],""])
                    parts.append([text[a:b],reading])
                    cursor = b
            if cursor < end: parts.append([text[cursor:end],""])
            # Keep original offsets, dictionary keys and speech weights for both displays.
            if variant:
                alternate = []
                at = i
                for surface, ruby in parts:
                    stop = at + len(surface)
                    if ruby:
                        alternate.append([surface, variant.reading(ruby)])
                    else:
                        rendered = surface
                        for a, b, label_text in reversed(replacements_latin):
                            if at <= a < b <= stop:
                                rendered = rendered[:a-at] + label_text + rendered[b-at:]
                        alternate.append([rendered, ""])
                    at = stop
            weight = sum(w for a,b,w in weights if i <= a < end)
            key = definition.key if definition else ""
            tokens.append(dict(offset=i,key=key,mask=flags.get(key,0), parts=parts, hint=label, weight=weight,
                               word=definition.word if definition else "",
                               readings=[v for _,v in definition.pronunciations] if definition else [],
                               meanings=definition.meanings[:5] if definition else []))
            if variant and alternate != parts:
                tokens[-1]["alternate"] = alternate
            i = end
        return dict(tokens=tokens, english=english)
