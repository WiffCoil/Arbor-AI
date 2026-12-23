"""A folder of notes and documents that Spedicus can search.

The files are the real thing: add, edit or delete them like any others. The
search index is rebuilt from them and can be thrown away.
"""
import datetime
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from .web import page_text

KINDS = {".txt", ".md", ".markdown", ".csv", ".json", ".html", ".htm", ".rst", ".log"}
MAX_FILE = 20_000_000
CHUNK = 1200
COMMON = set("""a about after all also am an and any are as at be because been but by can could
did do does for from get give had has have he help her him his how i if in into is it its just
know like make me more my need no not of on one or our out please she should show so some tell
than that the their them then there these they this to up us use want was we were what when
where which who why will with would you your""".split())


def words(text):
    """The words worth searching for, without repeats."""
    return list(dict.fromkeys(w for w in re.findall(r"\w+", text.lower())
                              if w not in COMMON and (len(w) > 2 or w.isdigit())))


def split(text, size=CHUNK):
    """Cut text into pieces of about one size, at line ends where possible."""
    pieces, current = [], ""
    for line in text.splitlines():
        while len(line) > size:
            cut = line.rfind(" ", size // 2, size)
            cut = cut if cut > 0 else size
            pieces.append((current + line[:cut]).strip())
            current, line = "", line[cut:]
        if len(current) + len(line) > size:
            pieces.append(current.strip())
            current = ""
        current += line + "\n"
    return [p for p in pieces + [current.strip()] if p]


def relevant(text, question, limit):
    """The parts of a long text that best match a question, in their own order."""
    if len(text) <= limit:
        return text
    pieces, wanted = split(text), [w[:6] for w in words(question)]
    scores = [sum(min(p.lower().count(w), 3) for w in wanted) for p in pieces]
    # The opening usually says what the page is.
    order = sorted(range(1, len(pieces)), key=lambda i: (-scores[i], i))
    keep, used = {0}, len(pieces[0])
    for i in order:
        if used + len(pieces[i]) > limit:
            break
        keep.add(i)
        used += len(pieces[i])
    return "\n...\n".join(pieces[i] for i in sorted(keep))


class Library:
    def __init__(self, folder, index):
        self.folder, self.index = Path(folder), Path(index)
        self.folder.mkdir(parents=True, exist_ok=True)

    def _open(self):
        try:
            return self._connect()
        except sqlite3.DatabaseError:  # Damaged. The files hold everything, so start over.
            self.index.unlink(missing_ok=True)
            return self._connect()

    def _connect(self):
        db = sqlite3.connect(self.index, timeout=10)
        try:
            db.execute("CREATE TABLE IF NOT EXISTS files (name TEXT PRIMARY KEY, stamp TEXT)")
            db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS pieces USING "
                       "fts5(name, body, tokenize='porter unicode61')")
        except sqlite3.DatabaseError:
            db.close()
            raise
        return db

    def _sync(self, db):
        """Bring the index up to date with the folder."""
        there = {}
        for path in self.folder.rglob("*"):
            if path.suffix.lower() in KINDS and path.is_file():
                info = path.stat()
                if info.st_size <= MAX_FILE:
                    there[path.relative_to(self.folder).as_posix()] = f"{info.st_mtime_ns} {info.st_size}"
        known = dict(db.execute("SELECT name, stamp FROM files"))
        for name in [n for n in known if there.get(n) != known[n]]:
            db.execute("DELETE FROM pieces WHERE name = ?", (name,))
            db.execute("DELETE FROM files WHERE name = ?", (name,))
        for name, stamp in there.items():
            if known.get(name) == stamp:
                continue
            try:
                text = (self.folder / name).read_bytes().decode("utf-8-sig", "replace")
            except OSError:
                continue
            if name.lower().endswith((".html", ".htm")):
                text = page_text(text)[1]
            db.executemany("INSERT INTO pieces VALUES (?, ?)", [(name, p) for p in split(text)])
            db.execute("INSERT INTO files VALUES (?, ?)", (name, stamp))
        db.commit()

    def search(self, question, limit=4):
        """Return [(file name, passage)], best first."""
        wanted = words(question)
        with closing(self._open()) as db:
            self._sync(db)
            if not wanted:
                return []
            query = " OR ".join(f'"{w}"' for w in wanted[:20])
            return db.execute("SELECT name, body FROM pieces WHERE pieces MATCH ? "
                              "ORDER BY bm25(pieces, 3.0, 1.0) LIMIT ?", (query, limit)).fetchall()

    def hint(self, question):
        """Names of files that look relevant: they share at least two words with it."""
        wanted = [w[:6] for w in words(question)]
        if len(wanted) < 2:
            return []
        names = [name for name, body in self.search(question, 8)
                 if sum(w in (name + " " + body).lower() for w in wanted) >= max(2, len(wanted) // 2)]
        return list(dict.fromkeys(names))[:3]

    def add(self, title, text):
        """Save a note. A note with the same title gets the new text added to it."""
        name = re.sub(r"[^\w \-]", "", title).strip()[:80] or "Note"
        path = self.folder / f"{name}.md"
        today = datetime.date.today().isoformat()
        old = path.read_text(encoding="utf-8").rstrip() + "\n\n" if path.exists() else f"# {title}\n\n"
        path.write_text(f"{old}*Saved {today}*\n\n{text.strip()}\n", encoding="utf-8")
        return path
