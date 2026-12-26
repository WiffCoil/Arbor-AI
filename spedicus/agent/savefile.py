"""The save file: everything Spedicus knows about its owner and itself, in one zip.

Loading checks the whole file first and puts it ready in a folder. The next start copies it into place, and
carries on with that if it was cut off, so it is never half done.
"""
import contextlib
import datetime
import json
import os
import re
import shutil
import sqlite3
import struct
import time
import zipfile
import zlib
from pathlib import Path

from .chats import Chats
from .library import KINDS

FORMAT = 1
MAX_FILES, MAX_BYTES, MAX_TEXT = 50_000, 8_000_000_000, 300_000_000
KEPT = 5  # Automatic copies of each kind.
CHATS = ("id", "title", "folder", "updated", "messages", "shown")
DEVICES = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)


class SaveError(Exception):
    """In words for the user."""


def safe(name):
    """Whether a name from a zip stays inside its folder and works on Windows too."""
    return len(name) < 230 and name.isprintable() and not re.search(r'[\\:*?"<>|]', name) and all(
        part.strip() == part and part and not part.endswith(".") and not DEVICES.fullmatch(part) for part in name.split("/"))


def put(data, target):
    """Write a file whole or not at all, also if the power fails. data is bytes, or a file to copy."""
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = target.with_name(target.name + ".tmp")
    try:
        with open(draft, "wb") as out:
            if isinstance(data, bytes):
                out.write(data)
            else:
                with open(data, "rb") as source:
                    shutil.copyfileobj(source, out, 1 << 20)
            out.flush()
            os.fsync(out.fileno())
        _patiently(lambda: draft.replace(target))
    except OSError:  # A full disk needs the room.
        with contextlib.suppress(OSError):
            draft.unlink(missing_ok=True)
        raise


def _patiently(change):
    """Virus scanners and OneDrive hold on to a file for a moment."""
    for attempt in range(10):
        try:
            return change()
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.5)


# What may be in a save file, and what it has to look like. Sign-ins and codes (youtube.json,
# guest-code.txt) and what can be downloaded or made again (addons, indexes) are left out on purpose.

def _texts(what, *names):
    return isinstance(what, dict) and all(isinstance(what.get(name), str) for name in names)


def _facts(what):
    return isinstance(what, list) and all(isinstance(fact, str) for fact in what)


def _decisions(what):
    return isinstance(what, dict) and _facts(what.get("rules")) and isinstance(what.get("decisions"), list) and all(
        _texts(d, "id", "time", "from", "question", "details", "answer", "reason", "note")
        and isinstance(d.get("owner"), bool) for d in what["decisions"])


def _suggestions(what):
    return isinstance(what, list) and all(_texts(i, "id", "from", "title", "text", "time") for i in what)


def _manner(what):
    return what in ("plain", "himself", "extra")


def _words(what):  # The book of wordbook.py. Its pictures lie beside it, so no name may lead anywhere else.
    return isinstance(what, list) and all(_texts(e, "word", "means", "looks", "page", "seen", "drawn") and _facts(e.get("about")) and isinstance(e.get("thing"), bool)
                                          and all(re.fullmatch(r"([\w-]+\.(png|seen))?", e[name]) for name in ("seen", "drawn")) for e in what)


def _world(what):  # world.py looks closer, and puts a damaged world aside.
    return isinstance(what, dict)


KNOWN = {r"memory\.json": _facts, r"boss\.json": _decisions, r"suggestions\.json": _suggestions, r"manner\.json": _manner,
         r"(feedback|actions|lessons)\.jsonl": "lines", r"world/[\w-]+\.json": _world, r"world/models/[\w-]+\.glb": "model",
         r"words/words\.json": _words, r"words/[\w-]+\.(png|seen)": "picture"}
STARTS = {"model": (b"glTF",), "picture": (b"\x89PNG", b"\xff\xd8\xff", b"RIFF")}  # How such a file begins.


def _fits(data, check):
    try:
        return check(json.loads(data))
    except (ValueError, TypeError, KeyError, RecursionError):
        return False


def _kind(name):
    return next((kind for pattern, kind in KNOWN.items() if re.fullmatch(pattern, name)), None)


def _ours(home):
    """The files of the home folder that belong in a save, by name."""
    paths = [*home.glob("*.json*"), *home.glob("world/*.json"), *home.glob("world/models/*.glb"), *home.glob("words/*")]
    return {name: p for p in paths if p.is_file() and _kind(name := p.relative_to(home).as_posix())}


def _notes(library):
    """The notes in the library, and how many other files there are."""
    files = {p.relative_to(library).as_posix(): p for p in sorted(library.rglob("*")) if p.is_file() and not p.is_symlink()}
    notes, seen, whole = {}, set(), library.resolve()
    for name, path in files.items():
        if path.suffix.lower() in KINDS and safe(name) and name.lower() not in seen and path.resolve().is_relative_to(whole):
            seen.add(name.lower())
            notes[name] = path
    return notes, len(files) - len(notes)


# Saving

def save(home, library, target, page=None, made=("", 0), lock=None):
    """Write everything to a zip. Returns how many files in the library were left out.
    What `unpack` would refuse goes under damaged/: it is kept, but one bad thing must not make the rest useless."""
    home, library, target = Path(home), Path(library), Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = target.with_name(target.name + ".part")
    try:
        with zipfile.ZipFile(draft, "w", zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as pack:
            pack.writestr("spedicus.json", json.dumps({
                "spedicus": "save file", "format": FORMAT, "version": list(made), "page": page or {},
                "time": datetime.datetime.now().isoformat(timespec="seconds")}))
            damaged = []
            if (home / "chats.db").exists():
                with contextlib.closing(sqlite3.connect(home / "chats.db", timeout=10)) as db, pack.open(
                        "chats.jsonl", "w", force_zip64=True) as out:
                    for row in db.execute(f"SELECT {', '.join(CHATS)} FROM chats"):  # One moment, whatever is saved meanwhile.
                        line = json.dumps(dict(zip(CHATS, row)), default=repr).encode() + b"\n"
                        out.write(line) if len(line) <= MAX_TEXT and _fits(line, _chat) else damaged.append(line)
            if damaged:
                pack.writestr("damaged/chats.jsonl", b"".join(damaged))
            with lock or contextlib.nullcontext():  # The world and what was learned in it have to fit together.
                texts = {name: path.read_bytes() for name, path in _ours(home).items() if _kind(name) not in STARTS}
            for name, data in texts.items():
                if name.endswith(".jsonl"):  # Without a line that is cut off.
                    data = b"".join(line for line in data.splitlines(True) if _fits(line, _world))
                fine = len(data) <= MAX_TEXT and (name.endswith(".jsonl") or _fits(data, _kind(name)))
                pack.writestr(("home/" if fine else "damaged/") + name, data)
            for name, path in _ours(home).items():
                if _kind(name) in STARTS:
                    with open(path, "rb") as model:
                        fine = model.read(4).startswith(STARTS[_kind(name)])
                    pack.write(path, ("home/" if fine else "damaged/") + name)
            notes, others = _notes(library)
            for name, path in notes.items():
                pack.write(path, "library/" + name)
            if len(pack.infolist()) > MAX_FILES or sum(i.file_size for i in pack.infolist()) > MAX_BYTES:
                raise SaveError("There is too much for one save file. Move large files out of Spedicus-Library.")
        _patiently(lambda: draft.replace(target))
        return others
    except (OSError, ValueError, sqlite3.Error) as exc:
        raise SaveError(f"The save file could not be made: {exc}.") from exc
    finally:
        draft.unlink(missing_ok=True)


def automatic(home, why):
    """A name for a copy that is made without being asked. The oldest ones go."""
    folder = Path(home) / "saves"
    for old in sorted(folder.glob(f"* {why}.zip"))[:1 - KEPT]:
        old.unlink(missing_ok=True)
    return folder / f"{datetime.datetime.now():%Y-%m-%d %H.%M.%S} {why}.zip"


# Loading. Strangers may send a file, so nothing in it is trusted.

def unpack(file, home, library):
    """Check all of a save file and put it ready in a folder. Changes nothing else. Returns the page's settings."""
    draft = Path(home) / "loading.part"
    shutil.rmtree(draft, ignore_errors=True)
    draft.mkdir(parents=True)
    try:
        with zipfile.ZipFile(file) as pack:
            items = pack.infolist()
            names = [i.filename for i in items]
            if "spedicus.json" not in names:
                raise SaveError("This is not a save file of Spedicus.")
            if len(items) > MAX_FILES or sum(i.file_size for i in items) > MAX_BYTES or len({n.lower() for n in names}) < len(names):
                raise SaveError("This save file is far too large, or damaged.")
            info = json.loads(_small(pack, "spedicus.json"))
            if not isinstance(info, dict) or info.get("spedicus") != "save file" or not isinstance(info.get("format"), int):
                raise SaveError("This is not a save file of Spedicus.")
            if info["format"] > FORMAT:
                raise SaveError("This file was made by a newer Spedicus. Update this one first.")
            (draft / "home").mkdir(), (draft / "library").mkdir()
            for item in items:
                name = item.filename
                place, _, rest = name.partition("/")
                if name in ("spedicus.json", "chats.jsonl") or place == "damaged":
                    continue
                kind = _kind(rest) if place == "home" else "note" if place == "library" and Path(rest).suffix.lower() in KINDS else None
                if not kind or not safe(name) or item.external_attr >> 28 == 0xA:
                    raise SaveError(f"There is something in this file that does not belong there: {name[:80]!r}.")
                if kind == "note" and not (Path(library) / rest).resolve().is_relative_to(Path(library).resolve()):
                    raise SaveError(f"This note would end up outside your library: {rest[:80]!r}.")
                if kind != "note" and kind not in STARTS:
                    data = _small(pack, name)
                    if not (all(_fits(line, _world) for line in data.splitlines()) if kind == "lines" else _fits(data, kind)):
                        raise SaveError(f"Part of this save file is damaged: {rest}.")
                with pack.open(item) as source:
                    if kind in STARTS and not source.read(4).startswith(STARTS[kind]):
                        raise SaveError(f"This is not a {'3D model' if kind == 'model' else 'picture'}: {rest}.")
                with pack.open(item) as source, _new(draft / name) as out:
                    shutil.copyfileobj(source, out, 1 << 20)
            chats = Chats(draft / "home" / "chats.db")
            if "chats.jsonl" in names:
                with pack.open("chats.jsonl") as lines, contextlib.closing(chats._open()) as db, db:
                    while line := lines.readline(MAX_TEXT + 1):
                        if len(line) > MAX_TEXT:
                            raise SaveError("A chat in this file is far too long.")
                        db.execute("INSERT INTO chats VALUES (?, ?, ?, ?, ?, ?)", _chat(json.loads(line)))
        page = info.get("page")
        return page if isinstance(page, dict) else {}
    except SaveError:
        shutil.rmtree(draft, ignore_errors=True)
        raise
    except (OSError, sqlite3.OperationalError) as exc:  # A full disk, not a bad file.
        shutil.rmtree(draft, ignore_errors=True)
        raise SaveError(f"The save file could not be read or unpacked: {exc}.") from exc
    except (ValueError, TypeError, KeyError, RuntimeError, EOFError, OverflowError, zipfile.BadZipFile, zlib.error, struct.error, sqlite3.Error) as exc:
        shutil.rmtree(draft, ignore_errors=True)
        raise SaveError("This file is damaged, or it is not a save file of Spedicus.") from exc


def _small(pack, name):
    if pack.getinfo(name).file_size > MAX_TEXT:
        raise SaveError(f"Part of this save file is far too large: {name[:80]}.")
    return pack.read(name)


def _new(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    return open(path, "xb")


def _chat(chat):
    """A chat from a save file as a row, if it is one that the page and the model can work with."""
    messages, shown = json.loads(chat["messages"]), json.loads(chat["shown"])
    fine = (re.fullmatch("[0-9a-f]{1,64}", chat["id"]) and _texts(chat, "title", "folder") and type(chat["updated"]) in (int, float)
            and isinstance(messages, list) and all(_texts(m, "role") for m in messages) and isinstance(shown, list) and shown
            and all(_texts(m, "role", *(("path",) if m.get("role") == "file" else ("name", "text") if "name" in m else ("text",)))
                    for m in shown))
    if not fine:
        raise ValueError("chat")
    return [chat[name] for name in CHATS]


def accept(home, library):
    """From here on the file will be loaded, whatever happens. A copy of what is there was just made."""
    home, library = Path(home), Path(library)
    draft, ready = home / "loading.part", home / "loading"
    need = sum(p.stat().st_size for p in draft.rglob("*") if p.is_file()) + 10_000_000
    free = min(shutil.disk_usage(p).free for p in (home, library) if p.is_dir())
    if free < need:
        shutil.rmtree(draft, ignore_errors=True)
        raise SaveError(f"This disk is too full. Make at least {(need - free) / 1e6:.0f} MB of room first.")
    put(json.dumps([sorted(_ours(home)), sorted(_notes(library)[0])]).encode(), draft / "old.json")
    shutil.rmtree(ready, ignore_errors=True)
    _patiently(lambda: draft.rename(ready))


def finish(home, library):
    """At the start, before anything is opened: put a loaded save file in place. Can be done again if it is cut off."""
    home, library = Path(home), Path(library)
    shutil.rmtree(home / "loading.part", ignore_errors=True)
    for left in ("outgoing.zip", "incoming.zip"):
        (home / "saves" / left).unlink(missing_ok=True)
    ready = home / "loading"
    if not ready.is_dir():
        return False
    for name in ("chats.db-journal", "library-index.db"):  # These belong to the old files.
        (home / name).unlink(missing_ok=True)
    # Only what the copy has goes: something may have been added since, if this start is a late one.
    ours, notes = json.loads((ready / "old.json").read_text(encoding="utf-8"))
    for source, target, old in ((ready / "home", home, ours), (ready / "library", library, notes)):
        new = {p.relative_to(source).as_posix(): p for p in source.rglob("*") if p.is_file()}
        for name, path in new.items():
            put(path, target / name)
        there = {name.lower() for name in new}
        for name in old:
            if name.lower() not in there:
                _patiently(lambda: (target / name).unlink(missing_ok=True))
    done = home / "loading.part"  # Renamed first, so that a half deleted one is never loaded.
    _patiently(lambda: ready.rename(done))
    shutil.rmtree(done, ignore_errors=True)
    return True
