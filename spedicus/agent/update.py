"""New versions from GitHub.

A new version gets a folder of its own in .spedicus/program, and one small file, state.json, says which
version to start. So nothing is ever half replaced, the last version stays ready to go back to, and the
folder that was downloaded, with whatever the user changed there, is never touched.

`launch` runs in the folder that was downloaded and may be years older than the program it starts. So these
must keep their meaning: SPEDICUS_LAUNCHED (the downloaded folder), exit code 75 for "start again" and 76 for
"it is not because of this version", state.json, version.txt, open.lock, and Spedicus.py as the file to start. Everything
else can change with an update.

Going back brings back the program, not the data. So a new version has to leave data that the one before it can read.
"""
import datetime
import hashlib
import http.client
import io
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from pathlib import Path

from . import savefile

# The project got a new name on GitHub. Where the new one is not known yet, the old one is asked.
NAMES = ("Spedicus-AI", "Arbor-AI")
NEWS = "https://api.github.com/repos/WiffCoil/{}/commits?sha=main&per_page=100"
ZIP = "https://codeload.github.com/WiffCoil/{}/zip/"
HERE = Path(__file__).resolve().parents[2]
RESTART, NOT_ITS_FAULT, TRIES, DAY = 75, 76, 3, 24 * 3600
MAX_ZIP, MAX_PROGRAM, MAX_FILES = 100_000_000, 400_000_000, 5000
NEEDED = {"Spedicus.py", "spedicus/agent/update.py", "spedicus/agent/version.txt", "spedicus/agent/page.html"}


class UpdateError(Exception):
    """In words for the user."""


def program_folder():
    return Path.home() / ".spedicus" / "program"


def from_git():
    return (HERE / ".git").exists()


def version(folder):
    """The commit and the time of the program in this folder, or ("", 0) if it does not say."""
    try:
        commit, made = (Path(folder) / "spedicus/agent/version.txt").read_text(encoding="utf-8").split()
        return commit, int(made)
    except (OSError, ValueError):
        return "", 0


# Which version to start. "" is the folder that was downloaded.

def read_state():
    try:
        state = json.loads((program_folder() / "state.json").read_text(encoding="utf-8"))
        return {**{"use": "", "last": None, "before": None, "home": "", "proved": True, "tries": 0, "failed": ""}, **state}
    except (OSError, ValueError, TypeError):
        return None


def write_state(state):
    program_folder().mkdir(parents=True, exist_ok=True)
    savefile.put(json.dumps(state).encode(), program_folder() / "state.json")


def folder_of(name):
    return program_folder() / name if name else Path(os.environ.get("SPEDICUS_LAUNCHED") or HERE)


def _note(state):
    """For the launcher, which has to go on, also when the disk is full."""
    try:
        write_state(state)
    except OSError as exc:
        print(f"Could not note which version is used: {exc}", flush=True)


def go_back(state, failed=False, write=write_state):
    """Swap to the version before this one. False if there is none. If that one does not start either, for
    instance because it cannot read newer data, `launch` swaps again."""
    last = state["last"]
    if last is None or not (folder_of(last) / "Spedicus.py").is_file():
        return False
    if failed:  # Nobody wants to go back to that one, but perhaps to the one before.
        state["failed"] = version(folder_of(state["use"]))[0]
    state.update(use=last, last=state["before"] if failed else state["use"], before=None, proved=failed, tries=0)
    write(state)
    return True


def _choose(state):
    """What to do about a newer download, a version that is gone, or one that never started properly."""
    commit, made = version(HERE)
    if commit != state["home"]:  # Started from another folder than last time.
        if state["use"] and made > version(folder_of(state["use"]))[1]:
            state.update(use="", last=state["use"], before=None, proved=False, tries=0)
        elif not state["use"] and state["last"] and made < version(folder_of(state["last"]))[1]:  # An old folder.
            state.update(use=state["last"], last="", before=None, proved=False, tries=0)
        state["home"] = commit
        _note(state)
    if state["use"] and not (folder_of(state["use"]) / "Spedicus.py").is_file():
        state.update(use="", last=None, proved=True)
        _note(state)
    if not state["proved"]:
        if state["tries"] >= TRIES and go_back(state, True, _note):
            print("That version did not start properly, so this is the one before it.", flush=True)
        else:
            state["tries"] += 1
            _note(state)


def _run(folder, again):
    """Run the program until it ends. Returns its exit code, or None if the user ended it."""
    env = {**os.environ, "SPEDICUS_LAUNCHED": str(HERE)}
    env.pop("SPEDICUS_RESTARTED", None)
    if again:
        env["SPEDICUS_RESTARTED"] = "1"
    child, ended = subprocess.Popen([sys.executable, str(folder / "Spedicus.py"), *sys.argv[1:]], env=env), []
    signal.signal(signal.SIGTERM, lambda *_: (ended.append(1), child.terminate()))
    while True:
        try:
            code = child.wait()
            return None if ended else code
        except KeyboardInterrupt:  # The program got it too, and is closing.
            ended.append(1)


def _alone():
    """Hold on to a file while this window is open. False if another window does: two would write over each
    other's things, and each start of a new version that is still loading would count as a failure of it."""
    home, held = Path.home() / ".spedicus", None
    try:
        if not (Path.home() / ".arbor").is_dir():  # Its old name, which can only be changed if the new one is free.
            home.mkdir(parents=True, exist_ok=True)
        held = open(home / "open.lock", "ab")
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, PermissionError):
        if held:
            held.close()
            return False
    except OSError:
        pass  # Not every disk can do this.
    _alone.held = held
    return True


def launch():
    """Start the version that is in use, start it again when it asks, and go back if a new one fails."""
    if not _alone():
        print("Spedicus is already open, or still starting, in another window. Close that one first, also if it is an older version.",
              file=sys.stderr, flush=True)
        return NOT_ITS_FAULT
    back = "--last-version" in sys.argv
    sys.argv = [a for a in sys.argv if a != "--last-version"]
    if from_git():
        if back:
            return "This copy came from git. Use git to go back to another version."
        code = _run(HERE, False)
        while code == RESTART:
            code = _run(HERE, True)
        return code
    state, again, failed = read_state(), False, False
    if back and not (state and go_back(state, write=_note)):
        print("There is no other version here to go back to.", flush=True)
    while True:
        if state:
            _choose(state)
        code = _run(folder_of(state["use"] if state else ""), again)
        state, again = read_state(), True
        if code == RESTART:
            print("\nStarting again. Leave this window open.", flush=True)
            failed = False
            continue
        if code == NOT_ITS_FAULT and state and not state["proved"]:  # Spedicus was still open, or there is no Ollama.
            _note({**state, "tries": max(0, state["tries"] - 1)})
            return code
        if code and state and not state["proved"] and not failed and go_back(state, True, _note):
            print("\nThat version did not start. Going back to the one before it.", flush=True)
            failed = True  # Once is enough, also if it could not be noted.
            continue
        return code


def restarted():
    """Whether the page is still open from before."""
    return bool(os.environ.get("SPEDICUS_RESTARTED"))


def started():
    """The program runs, so this version is good. Others than the last one can go."""
    state = read_state()
    if not state or from_git():
        return
    try:
        if not state["proved"]:
            state.update(proved=True, tries=0, before=None)
            if state["failed"] == version(HERE)[0]:
                state["failed"] = ""
            write_state(state)
        for folder in program_folder().iterdir():
            if folder.is_dir() and folder.name not in (state["use"], state["last"], HERE.name):
                shutil.rmtree(folder, ignore_errors=True)
    except OSError:
        pass  # Next time.


# Getting a new version

def _get(address, most):
    """Fetch something from GitHub, by the first name of the project that it knows."""
    for name in NAMES:
        try:
            return _fetch(address.format(name), most)
        except UpdateError as exc:
            if name == NAMES[-1] or getattr(exc.__cause__, "code", 0) != 404:
                raise


def _fetch(address, most):
    """Nothing about the user is sent."""
    request = urllib.request.Request(address, headers={"User-Agent": "Spedicus"})
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            if reply.url.split("/")[:3] != address.split("/")[:3]:
                raise UpdateError("GitHub sent Spedicus to another website, so it stopped.")
            data = reply.read(most + 1)
    except urllib.error.HTTPError as exc:
        busy = exc.code in (403, 429)
        raise UpdateError("GitHub is busy. Try again in an hour." if busy else f"GitHub answered with error {exc.code}.") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise UpdateError("Could not reach GitHub. Is the internet on, and the clock of this PC right?") from exc
    if len(data) > most:
        raise UpdateError("What GitHub sent is far larger than expected, so it was thrown away.")
    return data


def newest(commit, made):
    """The newest version on GitHub, or None if this is it."""
    try:
        commits = json.loads(_get(NEWS, 20_000_000))
        ids = [c["sha"] for c in commits]
        when = datetime.datetime.fromisoformat(commits[0]["commit"]["committer"]["date"].replace("Z", "+00:00")).timestamp()
        if not re.fullmatch("[0-9a-f]{40}", ids[0]):
            raise ValueError
        if commit in ids:
            commits = commits[:ids.index(commit)]
        elif when <= made:
            commits = []
        return {"commit": ids[0], "made": int(when), "news": _titles(commits)} if commits else None
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise UpdateError("GitHub sent something unexpected.") from exc


def _titles(commits):
    """The titles of the merged changes, or of single ones if nothing was merged."""
    merged, single = [], []
    for commit in commits:
        lines = [line.strip() for line in commit["commit"]["message"].splitlines() if line.strip()] or ["A change"]
        if lines[0].startswith("Merge pull request"):
            merged.append(lines[1] if len(lines) > 1 else lines[0])
        elif re.search(r" \(#\d+\)$", lines[0]):
            merged.append(lines[0].rsplit(" (", 1)[0])
        else:
            single.append(lines[0])
    return [title[:150] for title in (merged or single)[:20]]


def fetch(commit):
    """The files of a version, as {name: bytes}."""
    data = _get(ZIP + commit, MAX_ZIP)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as pack:
            if pack.comment.decode("ascii", "replace") != commit:
                raise UpdateError("GitHub sent another version than asked for.")
            items = [i for i in pack.infolist() if not i.is_dir()]
            if len(items) > MAX_FILES or sum(i.file_size for i in items) > MAX_PROGRAM:
                raise UpdateError("The new version is far larger than expected, so it was thrown away.")
            files = {}
            for item in items:
                name = item.filename.partition("/")[2]  # All of it is in one folder.
                if not savefile.safe(name) or item.external_attr >> 28 == 0xA:
                    raise UpdateError(f"The new version has a file with a strange name: {name[:80]!r}.")
                files[name] = pack.read(item)
            return files
    except (zipfile.BadZipFile, zlib.error, RuntimeError, EOFError, OSError, ValueError) as exc:
        raise UpdateError("The new version did not arrive whole. Try again.") from exc


def digest(data):
    return hashlib.sha256(data).hexdigest()


def changed_files(folder, original):
    """Program files that the user changed or added, as {name: bytes}. original is {name: digest}."""
    found = {}
    for path in [folder / name for name in original] + [p for p in (folder / "spedicus").rglob("*") if p.is_file()]:
        name = path.relative_to(folder).as_posix()
        if "__pycache__" not in name and path.is_file() and digest(data := path.read_bytes()) != original.get(name):
            found[name] = data
    return found


def install(commit, sure=False):
    """Put a version in a folder of its own, checked and with the user's changes. Returns its name, and
    the files that both the user and the new version changed ("" if that cannot be told). Without sure, it
    stops if there are any."""
    files = fetch(commit)
    if not NEEDED <= files.keys():
        raise UpdateError("The new version is not complete.")
    note = json.dumps({name: digest(data) for name, data in files.items()}).encode()
    try:
        original = json.loads((HERE / "files.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        try:
            original = {name: digest(data) for name, data in fetch(version(HERE)[0] or "unknown").items()}
        except UpdateError:
            original = None
    both = [] if original else [""]
    for name, data in (changed_files(HERE, original) if original else {}).items():
        if name in files and digest(files[name]) != original.get(name):
            both.append(name)
        else:
            files[name] = data
    if both and not sure:
        return None, sorted(both)
    for name, data in files.items():
        if name.endswith(".py"):
            try:
                compile(data, name, "exec", dont_inherit=True)
            except (SyntaxError, ValueError) as exc:
                raise UpdateError(f"The new version does not work with this Python ({sys.version.split()[0]}): {name}.") from exc
    state = read_state()
    if state and state["last"] == commit[:12]:
        write_state({**state, "last": None})  # It is about to be replaced.
    folder = folder_of(commit[:12])
    shutil.rmtree(folder, ignore_errors=True)
    try:
        for name, data in {**files, "files.json": note}.items():
            savefile.put(data, folder / name)
        # Does it load at all?
        subprocess.run([sys.executable, str(folder / "Spedicus.py"), "--help"], env={**os.environ, "SPEDICUS_LAUNCHED": "1"},
                       check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    except subprocess.SubprocessError as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise UpdateError("The new version does not start on this PC.") from exc
    except OSError as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise UpdateError(f"The new version could not be stored: {exc}.") from exc
    return folder.name, sorted(both)


class Updates:
    """What the page can ask for: a new version, the last one, or loading a save file. One at a time."""

    def __init__(self, agent, desk, world=None):
        self.agent, self.desk, self.world, self.lock = agent, desk, world, threading.Lock()
        self.online, self.git = agent.toolbox.online, from_git()
        self.newer, self.checked = None, False
        self.doing, self.problem, self.changed, self.run = "", "", [], secrets.token_hex(4)
        self.page = None  # The settings of the page from a save file.
        self.restarting, self.end = False, lambda: None  # end closes the server.
        self.saving = threading.Lock()

    def state(self):
        commit, made = version(HERE)
        state = read_state() if not self.git else None
        last = version(folder_of(state["last"])) if state and state["last"] is not None else ("", 0)
        newer = self.newer
        return {"run": self.run, "made": made, "git": self.git, "online": self.online, "newer": newer, "checked": self.checked,
                "last": last[1] if last[1] < made else 0, "failed": bool(newer and state and state["failed"] == newer["commit"]),
                # Not the button at the top for a version that failed, or that the user left.
                "offer": bool(newer and newer["commit"] not in (last[0], state and state["failed"])),
                "doing": self.doing, "problem": self.problem, "changed": self.changed, "page": self.page,
                "saves": str(self.agent.toolbox.home / "saves")}

    def check(self):
        if self.git or not self.online:
            return
        self.newer, self.checked = newest(*version(HERE)), True

    def watch(self):
        """Look for a new version now and once a day. Nobody asked, so nobody hears of a problem."""
        def look():
            while True:
                try:
                    self.check()
                except UpdateError:
                    pass
                time.sleep(DAY)
        if self.online and not self.git:
            threading.Thread(target=look, daemon=True).start()

    def begin(self, doing, job, *args):
        """Do a job in the background. The page asks how it goes."""
        with self.lock:
            if self.doing:
                raise ValueError("Spedicus is already busy with that.")
            if self.agent.toolbox.private:
                raise ValueError("A private chat is open, and it would be lost. Close it when you are done with it, and try again.")
            self.doing, self.problem, self.changed = doing, "", []

        def work():
            try:
                job(*args)
            except (UpdateError, savefile.SaveError) as exc:
                self.problem = f"{exc} Nothing was changed."
            except Exception as exc:
                self.problem = f"That did not work: {exc}. Nothing was changed."
            finally:
                if not self.restarting:
                    self.doing = ""
        threading.Thread(target=work, daemon=True).start()

    def update(self, sure):
        if self.git or not self.newer:
            raise UpdateError("There is no newer version.")
        name, both = install(self.newer["commit"], sure)
        if name is None:
            self.changed = both
            return
        now = read_state() or {"use": "", "failed": ""}
        self.restart("before an update", lambda: write_state(
            {**now, "use": name, "last": now["use"], "before": now.get("last"), "home": version(HERE)[0] if not now["use"] else now["home"],
             "proved": False, "tries": 0}))

    def back(self):
        state = read_state()
        if self.git or not state or state["last"] is None:
            raise UpdateError("There is no earlier version here.")

        def change():
            if not go_back(state):
                raise UpdateError("The earlier version is gone.")
        self.restart("before going back", change)

    def load(self, file, page):
        """Check a save file, and put it in place at the next start."""
        try:
            toolbox = self.agent.toolbox
            found = savefile.unpack(file, toolbox.home, toolbox.library.folder)

            def change():
                savefile.accept(toolbox.home, toolbox.library.folder)
                self.page = found
            self.restart("before loading", change, page)
        finally:
            Path(file).unlink(missing_ok=True)

    def save(self, target, page=None):
        toolbox = self.agent.toolbox
        with self.saving:
            return savefile.save(toolbox.home, toolbox.library.folder, target, page, version(HERE), self.world and self.world.lock)

    def restart(self, why, change, page=None):
        """Wait for the owner's own work, keep a copy of everything, make the change and start again."""
        self.doing = "Waiting until Spedicus is done with its work…"
        while not self.desk.take():
            time.sleep(1)
        try:
            if self.agent.toolbox.private:
                raise UpdateError("A private chat is open, and it would be lost. Close it when you are done with it, and try again.")
            self.doing = "Keeping a copy of your things…"
            self.save(savefile.automatic(self.agent.toolbox.home, why), page)
            change()
            self.restarting, self.doing = True, "Starting again…"
        finally:
            if not self.restarting:
                self.desk.leave()
        time.sleep(1.5)  # So that the page hears of it.
        force = threading.Timer(30, os._exit, [RESTART])  # In case something does not let go.
        force.daemon = True
        force.start()
        self.end()
