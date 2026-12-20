"""Shared, per-language word assistance. One connection per UI or helper."""
import json
import sqlite3
from ..paths import config_file, local_data_dir, study_dir, shared_library, _roaming_app_data

HIDE, READING, PREFER = 1, 2, 4


class WordStore:
    def __init__(self, folder=None):
        root = folder or study_dir()
        root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(root / "word-preferences.sqlite3", timeout=.5)
        self.revision = None
        self.words = {}
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute("CREATE TABLE IF NOT EXISTS words(lang TEXT, word TEXT, mask INTEGER, PRIMARY KEY(lang,word))")
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            shared = folder is None and shared_library()
            if version == 0:
                path = (folder / "config.json" if folder else
                        _roaming_app_data() / "config.json" if shared else config_file())
                legacy = {}
                if path.exists():
                    legacy = json.loads(path.read_text(encoding="utf-8-sig")).get("Immersion",{}).get("WordExclusions",{})
                for code, words in legacy.items():
                    if isinstance(words, dict):
                        self.db.executemany("INSERT OR IGNORE INTO words VALUES(?,?,?)",
                            ((code,k,v) for k,v in words.items() if k and v in (1,2,3,4,6)))
                self.db.execute("PRAGMA user_version=1")
            if shared and version < 2:
                # Import the old helper's preferences once. Never resurrect removed rules.
                old = local_data_dir() / "word-preferences.sqlite3"
                if old.is_file() and old.parent.resolve() != root.resolve():
                    source = sqlite3.connect(old.resolve().as_uri()+"?mode=ro", uri=True)
                    try:
                        for code,key,mask in source.execute("SELECT lang,word,mask FROM words"):
                            if key and mask in (1,2,3,4,6):
                                self.db.execute("""INSERT INTO words VALUES(?,?,?)
                                    ON CONFLICT(lang,word) DO UPDATE SET mask=
                                    ((words.mask | excluded.mask) & 2) |
                                    CASE WHEN words.mask & 5 THEN words.mask & 5 ELSE excluded.mask & 5 END""",
                                    (code,key,mask))
                    finally:
                        source.close()
                self.db.execute("PRAGMA user_version=2")
        self.refresh()

    def refresh(self):
        version = self.db.execute("PRAGMA data_version").fetchone()[0]
        if self.revision == version:
            return False
        snapshot = {}
        for code,key,mask in self.db.execute("SELECT lang,word,mask FROM words"):
            snapshot.setdefault(code,{})[key] = mask
        self.revision, self.words = version, snapshot
        return True

    def update(self, code, key, value, fields=7):
        """Merge only the edited flags, even if another window changed the same word."""
        if value not in (0,1,2,3,4,6) or fields not in (2,5,7):
            raise ValueError("Invalid assistance flags")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if key is None:
                self.db.execute("DELETE FROM words WHERE lang=?", (code,))
            else:
                row = self.db.execute("SELECT mask FROM words WHERE lang=? AND word=?", (code,key)).fetchone()
                mask = ((row[0] if row else 0) & ~fields) | (value & fields)
                if mask:
                    self.db.execute("INSERT OR REPLACE INTO words VALUES(?,?,?)", (code,key,mask))
                else:
                    self.db.execute("DELETE FROM words WHERE lang=? AND word=?", (code,key))
        self.revision = None
        self.refresh()
