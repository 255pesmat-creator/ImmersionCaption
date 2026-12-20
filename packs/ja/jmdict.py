"""Install and query the optional offline JMdict English index."""
from dataclasses import replace
import argparse
import gzip
import shutil
import sqlite3
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from app.paths import local_data_dir
from .japanese import Token, segment
from .kana import KANA

SOURCE = "https://www.edrdg.org/pub/Nihongo/JMdict_e.gz"
CREDIT = "JMdict © Electronic Dictionary Research and Development Group (CC BY-SA 4.0)"


def index_path():
    return local_data_dir() / "dictionaries" / "jmdict.sqlite3"


def available_index():
    bundled = Path(__file__).with_name("jmdict.sqlite3")
    return bundled if bundled.is_file() else index_path()


def _rows(entry):
    spellings = {k.findtext("keb"): k.find("ke_pri") is not None for k in entry.findall("k_ele")}
    readings = entry.findall("r_ele")
    tags = ""
    for number, sense in enumerate(entry.findall("sense")):
        tags = " ".join(p.text for p in sense.findall("pos") if p.text) or tags
        gloss = "; ".join(g.text for g in sense.findall("gloss") if g.text)
        if not gloss:
            continue
        allowed = {e.text for e in sense.findall("stagk")}
        pronounced = {e.text for e in sense.findall("stagr")}
        kana_only = any("kana alone" in m.text for m in sense.findall("misc") if m.text)
        for r in readings:
            kana = r.findtext("reb")
            if pronounced and kana not in pronounced:
                continue
            restrict = {e.text for e in r.findall("re_restr")}
            forms = [] if r.find("re_nokanji") is not None else [
                k for k in spellings if (not restrict or k in restrict) and (not allowed or k in allowed)]
            if allowed and not forms:
                continue
            priority = r.find("re_pri") is not None
            for key in forms + [kana]:
                rank = (0 if priority or spellings.get(key) else 2) + int(key == kana and bool(forms) and not kana_only)
                yield key, kana, tags, rank, number, gloss


def build(source: Path, target: Path, minimum=1):
    """Stream the XML, then atomically publish only a complete index."""
    target.parent.mkdir(parents=True, exist_ok=True)
    # Inherit the destination folder's permissions, not a private temp folder's ACL.
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        db = sqlite3.connect(staging)
        count = 0
        try:
            db.execute("CREATE TABLE senses(word, reading, tags, rank, seq, gloss)")
            with gzip.open(source, "rb") as stream:
                events = ET.iterparse(stream, events=("start", "end"))
                _, root = next(events)
                if root.tag != "JMdict":
                    raise ValueError("Unexpected dictionary format")
                for event, node in events:
                    if event == "end" and node.tag == "entry":
                        db.executemany("INSERT INTO senses VALUES(?,?,?,?,?,?)", _rows(node))
                        count += 1
                        root.clear()
            if count < minimum or not db.execute("SELECT 1 FROM senses LIMIT 1").fetchone():
                raise ValueError("Incomplete JMdict download")
            db.execute("CREATE INDEX words ON senses(word)")
            db.execute("CREATE TABLE attribution(credit,source)")
            db.execute("INSERT INTO attribution VALUES(?,?)", (CREDIT, SOURCE))
            db.commit()
        finally:
            db.close()
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)
    return count


def install():
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "JMdict_e.gz"
        with urllib.request.urlopen(SOURCE, timeout=60) as response, archive.open("wb") as out:
            shutil.copyfileobj(response, out)
        return build(archive, index_path(), minimum=100_000)


class Lexicon:
    """Open one read-only connection per background worker. Never downloads data."""

    def __init__(self, path=None):
        self.path = path or available_index()
        self.db = None

    def __enter__(self):
        if self.path.is_file():
            self.db = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)
        return self

    def __exit__(self, *args):
        if self.db is not None:
            self.db.close()
            self.db = None

    def lookup(self, token: Token, *, manual=False) -> list[str]:
        if self.db is None or (not manual and not token.candidate):
            return []
        return self._senses(token)[0]

    def _senses(self, token):
        pos = {"名詞": "noun", "動詞": "verb", "形容詞": "adjective",
               "形状詞": "adjectiv", "副詞": "adverb", "助詞": "particle",
               "代名詞": "pronoun", "助動詞": "auxiliary", "接続詞": "conjunction",
               "感動詞": "interjection"}.get(token.pos, "")
        # Sudachi reads the inflected surface, not necessarily the dictionary form.
        reading = token.reading.translate(KANA) if token.surface == token.lemma else ""
        key = token.lemma
        rows = self.db.execute("""
            SELECT gloss, reading, tags, rank FROM senses WHERE word=?
            ORDER BY (reading=?) DESC, (instr(tags,?)>0) DESC, rank, seq, rowid
        """, (key, reading, pos))
        rows = list(rows)
        if reading:
            rows = [r for r in rows if r[1] == reading] or rows
        # Avoid matching "verb" inside "adverb" or "noun" inside "pronoun".
        compatible = [r for r in rows if any(tag.startswith(pos) for tag in r[2].split())]
        chosen = compatible or rows
        return list(dict.fromkeys(row[0] for row in chosen)), any(row[3] < 2 for row in chosen)

    @staticmethod
    def _groups(text, tokens, start):
        """Try bounded, token-aligned compounds and expressions, longest first."""
        head = tokens[start]
        if head.pos not in {"名詞", "接頭辞"} or head.unknown:
            return
        for stop in range(min(len(tokens), start+4), start+1, -1):
            group = tokens[start:stop]
            last = group[-1]
            word = text[head.start:last.end]
            if len(word) > 14 or any(t.unknown for t in group):
                continue
            if (last.pos == "動詞" and last.lemma == last.surface and len(group) >= 3
                    and group[-2].surface in {"を", "が", "に", "で"}
                    and all(t.pos in {"接頭辞", "名詞"} for t in group[:-2])):
                pos, subtype = "動詞", "慣用句"
            elif word == "本当に":
                pos, subtype = "副詞", "一般"
            elif (all(t.pos in {"名詞", "接尾辞"} for t in group[1:])
                  and any(t.pos == "名詞" for t in group)
                  and all(t.subtype != "数詞" for t in group)):
                pos, subtype = "名詞", "普通名詞"
            else:
                continue
            yield stop, Token(head.start, last.end, word, word, "".join(t.reading for t in group),
                              pos, subtype, False)


    def word_at(self, text, offset):
        tokens = segment(text)
        for index, token in enumerate(tokens):
            if not token.start <= offset < token.end:
                continue
            if self.db is not None and token.pos in {"接頭辞", "名詞", "接尾辞"}:
                for i in range(max(0, index-3), index+1):
                    for stop, group in self._groups(text, tokens, i):
                        if stop > index and group.pos == "名詞" and self.lookup(group):
                            return group
            return token
        return None

    def analyze(self, text, tokens=None):
        if self.db is None:
            return []
        tokens = segment(text) if tokens is None else tokens
        result = []
        i = 0
        while i < len(tokens):
            token = tokens[i]
            # A noun directly followed by する forms a single predicate. Don't
            # translate just the stem and strand its conjugation in the caption.
            if (token.pos == "名詞" and i+1 < len(tokens) and tokens[i+1].lemma == "する"):
                i += 1
                continue
            for stop, compound in self._groups(text, tokens, i):
                meanings, common = self._senses(compound)
                if meanings:
                    result.append((replace(compound, common=None if compound.subtype == "慣用句" else common),
                                   meanings))
                    i = stop
                    break
            else:
                i += 1
                if not token.candidate:
                    continue
                meanings, common = self._senses(token)
                if meanings:
                    result.append((replace(token, common=common), meanings))
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Download or refresh JMdict")
    parser.add_argument("text", nargs="?")
    args = parser.parse_args()
    print(CREDIT, SOURCE)
    if args.install:
        print(install(), "entries installed")
    if args.text:
        with Lexicon() as lex:
            if lex.db is None:
                parser.error("Run with --install first")
            for token, senses in lex.analyze(args.text):
                print(token.surface, token.lemma, " | ".join(senses[:3]), sep="  ")
