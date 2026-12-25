import contextlib
import http.client
import io
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from spedicus.agent import savefile, update
from spedicus.agent.chats import Chats
from spedicus.agent.server import Server
from tests.test_agent import Base, ServerTests

ROOT = Path(__file__).resolve().parents[1]
A, B, C, D = ("a" * 40, 1000), ("b" * 40, 2000), ("c" * 40, 3000), ("d" * 40, 4000)
FILES = [ROOT / name for name in ("Spedicus.py", "Spedicus.cmd", "README.md")] + [
    p for p in (ROOT / "spedicus").rglob("*") if p.is_file() and "__pycache__" not in p.parts]


def spoiled(line):
    """Spedicus.py with this at the start of its work."""
    source, home = (ROOT / "Spedicus.py").read_text(encoding="utf-8"), "    home = Path.home()\n"  # Also with the line endings of Windows.
    assert source.count(home) == 1
    return source.replace(home, f"    {line}\n").encode()


def program(github, made, **changes):
    """The files of a version, that looks for new ones at a pretended GitHub."""
    files = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in FILES}
    source = files["spedicus/agent/update.py"].decode()
    for real in ("https://api.github.com", "https://codeload.github.com"):
        assert real in source
        source = source.replace(real, github)
    files["spedicus/agent/update.py"] = source.encode()
    files["Spedicus.cmd"] = re.sub(rb"\r?\n", b"\r\n", files["Spedicus.cmd"])  # As .gitattributes has it.
    files["spedicus/agent/version.txt"] = f"{made[0]} {made[1]}\n".encode()
    files.update({name.replace("__", "/"): text for name, text in changes.items()})
    return {name: data for name, data in files.items() if data is not None}


def pack(files, comment="", top="Arbor-AI-main/"):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.comment = comment.encode()
        for name, data in files.items():
            z.writestr(top + name, data)
    return out.getvalue()


class Internet:
    """Pretends to be GitHub and Ollama."""

    def __init__(self):
        self.versions, self.titles = {}, {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path.startswith("/repos/"):
                    order = sorted(outer.versions, key=lambda v: -v[1])
                    body = json.dumps([{"sha": v[0], "commit": {"message": f"Merge pull request #1 from x\n\n{outer.titles.get(v, 'First')}",
                                       "committer": {"date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(v[1]))}}} for v in order]).encode()
                elif "/zip/" in self.path:
                    found = [v for v in outer.versions if v[0] == self.path.rsplit("/", 1)[1]]
                    if not found:
                        return self.send_error(404)
                    body = pack(outer.versions[found[0]], found[0][0])
                else:
                    body = json.dumps({"version": "1", "models": [{"name": "fake", "size": 1, "size_vram": 1}]}).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"message": {"content": "Hello"}, "done": true}\n')

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.handle_error = lambda *args: None  # Spedicus was closed meanwhile.
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class UpdateTests(unittest.TestCase):
    """The program as people have it: a folder from a zip, a home folder, and a black window."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home, self.folder = self.root / "hömé", self.root / "Arbor AI-main (é)"
        self.home.mkdir()
        self.net = Internet()
        self.addCleanup(self.net.close)
        self.release(A)
        for name, data in self.net.versions[A].items():
            savefile.put(data, self.folder / name)
        with contextlib.closing(__import__("socket").socket()) as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.process = None
        self.addCleanup(self.close)

    def release(self, made, title="First", **changes):
        self.net.versions[made] = program(self.net.address, made, **changes)
        self.net.titles[made] = title

    def start(self, *more, wait=True):
        env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home)}
        env.pop("SPEDICUS_LAUNCHED", None)
        start = ["cmd", "/c", str(self.folder / "Spedicus.cmd")] if sys.platform == "win32" else [sys.executable, str(self.folder / "Spedicus.py")]
        # Each window has a file of its own: on Windows, programs that share one write over each other's lines.
        self.out = open(self.root / f"out-{len(self.windows()):02}.txt", "wb")
        self.addCleanup(self.out.close)
        self.process = subprocess.Popen([*start, "--no-browser", "--no-leak-check", "--model", "fake", "--ollama", self.net.address,
                                         "--port", str(self.port), *more], env=env, stdin=subprocess.DEVNULL, stdout=self.out, stderr=self.out, start_new_session=True)
        return self.until(lambda s: True) if wait else None

    def close(self):
        if self.process and self.process.poll() is None:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)], capture_output=True)
            else:
                self.process.terminate()
            self.process.wait(20)

    def windows(self):
        """What each window said."""
        return [path.read_text(encoding="utf-8", errors="replace") for path in sorted(self.root.glob("out-*.txt"))]

    def said(self):
        return "\n".join(self.windows())

    def ask(self, path="/api/update", body=None, kind="application/json"):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        with contextlib.closing(conn):
            if body is None:
                conn.request("GET", path)
            else:
                conn.request("POST", path, body if isinstance(body, bytes) else json.dumps(body),
                             {"Content-Type": kind, "Origin": f"http://127.0.0.1:{self.port}"})
            reply = conn.getresponse()
            data = reply.read()
            return data if reply.getheader("Content-Type", "").startswith("application/zip") or "zip" in reply.getheader("Content-Disposition", "") else json.loads(data)

    def until(self, fits, seconds=60):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                state = self.ask()
                if fits(state):
                    return state
            except (OSError, http.client.HTTPException):
                pass
            time.sleep(0.2)
        self.fail("It took too long.\n" + self.said())

    def after(self, run):
        return self.until(lambda s: s["run"] != run)

    def test_update_fail_go_back(self):
        state = self.start()
        state = self.until(lambda s: s["checked"])
        self.assertEqual((state["made"], state["newer"], state["offer"], state["last"]), (1000, None, False, 0))
        # A new version. The user changed a file that it leaves alone, and added one.
        self.release(B, "Better trees", spedicus__agent__fresh=b"new", spedicus__agent__guest_html=None)
        (self.folder / "README.md").write_text("mine", encoding="utf-8")
        (self.folder / "spedicus" / "mine.py").write_text("x = 1", encoding="utf-8")
        state = self.ask(body={"do": "check"})
        self.assertEqual((state["newer"]["news"], state["offer"]), (["Better trees"], True))
        self.ask(body={"do": "update"})
        state = self.after(state["run"])
        self.assertEqual((state["made"], state["last"], state["offer"]), (2000, 1000, False), self.said())
        new = self.home / ".spedicus" / "program" / B[0][:12]
        self.assertEqual((new / "README.md").read_text(encoding="utf-8"), "mine")
        self.assertTrue((new / "spedicus" / "mine.py").exists())
        self.assertTrue((new / "spedicus/agent/fresh").exists())
        self.assertEqual((self.folder / "README.md").read_text(encoding="utf-8"), "mine")
        self.assertEqual(len(list((self.home / ".spedicus" / "saves").glob("* before an update.zip"))), 1)
        # The next one crashes at the start, so the last one comes back by itself.
        self.release(C, "Oops", **{"Spedicus.py": spoiled("raise RuntimeError('broken')")})
        self.ask(body={"do": "check"})
        self.ask(body={"do": "update"})
        self.after(state["run"])
        state = self.until(lambda s: s["checked"])
        self.assertEqual((state["made"], state["failed"], state["offer"]), (2000, True, False))
        self.assertEqual(state["last"], 1000)  # It can still go back further.
        self.assertIn("Going back to the one before it", self.said())
        # One that is not even Python is never installed.
        self.release(D, "Worse", **{"spedicus/agent/loop.py": b"def ("})
        self.ask(body={"do": "check"})
        self.ask(body={"do": "update"})
        state = self.until(lambda s: not s["doing"])
        self.assertIn("does not work with this Python", state["problem"])
        # Closed and started again it is still the new version, and it can go back.
        self.close()
        self.assertEqual(self.start()["made"], 2000)

    def test_go_back_and_a_newer_download(self):
        self.start()
        self.release(B, "Better")
        state = self.ask(body={"do": "check"})
        self.ask(body={"do": "update"})
        state = self.after(state["run"])
        self.ask(body={"do": "back"})
        state = self.after(state["run"])
        state = self.until(lambda s: s["checked"])
        self.assertEqual((state["made"], state["offer"], state["newer"]["made"]), (1000, False, 2000))
        self.ask(body={"do": "update"})  # Again after all.
        self.assertEqual(self.after(state["run"])["made"], 2000)
        self.close()
        self.assertEqual(self.start("--last-version")["made"], 1000)
        self.close()
        self.release(C)  # Downloaded by hand.
        self.folder = self.root / "second"
        for name, data in self.net.versions[C].items():
            savefile.put(data, self.folder / name)
        self.assertEqual(self.start()["made"], 3000)

    def test_the_users_change_is_not_dropped_unasked(self):
        self.start()
        mine = self.folder / "spedicus/agent/tools.py"
        mine.write_bytes(mine.read_bytes() + b"\n# mine\n")
        self.release(B, "Better", **{"spedicus/agent/tools.py": (ROOT / "spedicus/agent/tools.py").read_bytes() + b"\n# theirs\n"})
        self.ask(body={"do": "check"})
        self.ask(body={"do": "update"})
        state = self.until(lambda s: not s["doing"])
        self.assertEqual((state["made"], state["changed"]), (1000, ["spedicus/agent/tools.py"]))
        self.ask(body={"do": "update", "sure": True})
        self.assertEqual(self.after(state["run"])["made"], 2000)
        self.assertIn(b"# mine", mine.read_bytes())

    def test_a_version_that_never_gets_ready_is_left_after_some_tries(self):
        self.start()
        self.release(B, "Hangs", **{"Spedicus.py": spoiled("print('hanging', flush=True), time.sleep(99)")})
        self.ask(body={"do": "check"})
        self.ask(body={"do": "update"})
        for tries in range(1, 4):
            end = time.monotonic() + 40
            while self.said().count("hanging") < tries and time.monotonic() < end:
                time.sleep(0.1)
            self.assertEqual(self.said().count("hanging"), tries)
            self.close()  # The window is closed, or the power fails.
            state = self.start(wait=tries == 3)
        self.assertEqual(state["made"], 1000)

    def newer(self, title="Better", **changes):
        """Update to version B, without waiting for it. Returns the run that ends."""
        self.release(B, title, **changes)
        run = self.ask(body={"do": "check"})["run"]
        self.ask(body={"do": "update"})
        return run

    def test_more_windows_while_a_new_version_loads(self):
        self.start()
        run = self.newer(**{"Spedicus.py": spoiled("home = print('loading', flush=True) or time.sleep(6) or Path.home()")})
        end = time.monotonic() + 40
        while "loading" not in self.said() and time.monotonic() < end:
            time.sleep(0.1)
        first = self.process
        for _ in range(update.TRIES + 1):  # Impatient. Each would have counted as a start that failed.
            self.start(wait=False)
            code = self.process.wait(30)
            if sys.platform != "win32":  # There, Spedicus.cmd waits for a key, and then its code is 0.
                self.assertEqual(code, update.NOT_ITS_FAULT)
        self.process = first
        self.assertEqual(self.after(run)["made"], 2000)
        self.assertEqual(["in another window" in said for said in self.windows()], [False] + [True] * (update.TRIES + 1), self.windows())

    def test_going_back_when_nothing_can_be_noted(self):
        self.start()
        # The disk is full, say. A folder with the name of the draft has the same effect.
        run = self.newer(**{"Spedicus.py": spoiled("(Path.home() / '.spedicus/program/state.json.tmp').mkdir(), 1 / 0")})
        self.assertEqual(self.after(run)["made"], 1000)
        self.assertIn("Could not note", self.said())

    def test_an_old_version_that_no_longer_starts(self):
        self.start()
        run = self.newer()
        self.assertEqual(self.after(run)["made"], 2000)
        self.close()
        (self.folder / "spedicus/agent/tools.py").unlink()  # The launcher in this folder needs none of that.
        state = self.start()
        self.assertEqual(state["made"], 2000)
        self.ask(body={"do": "back"})
        self.assertEqual(self.after(state["run"])["made"], 2000)
        self.assertIn("did not start", self.said())

    def test_an_older_folder_starts_the_newest_version(self):
        self.start()
        self.after(self.newer())
        self.close()
        old, self.folder = self.folder, self.root / "second"
        self.release(C)
        for name, data in self.net.versions[C].items():
            savefile.put(data, self.folder / name)
        self.assertEqual(self.start()["made"], 3000)
        self.close()
        self.folder = old  # The old shortcut.
        self.assertEqual(self.start()["made"], 2000)

    def test_the_old_name_is_still_carried_over(self):
        savefile.put(b'["Likes oaks"]', self.home / ".arbor" / "memory.json")
        self.start()
        self.assertEqual((self.home / ".spedicus" / "memory.json").read_bytes(), b'["Likes oaks"]')

    def test_a_second_one_does_not_start_or_count_as_a_failure(self):
        self.start()
        self.release(B, "Better")
        second = self.root / "second"
        for name, data in self.net.versions[B].items():
            savefile.put(data, second / name)
        source = second / "spedicus/agent/update.py"  # As with the first versions, which did not hold on to a file.
        source.write_text(source.read_text(encoding="utf-8").replace("if not _alone():", "if False:"), encoding="utf-8")
        update_state, installed = self.home / ".spedicus/program/state.json", A[0][:12]
        for name, data in self.net.versions[A].items():
            savefile.put(data, update_state.parent / installed / name)
        savefile.put(json.dumps({"use": installed, "last": None, "home": A[0], "proved": True, "tries": 0, "failed": ""}).encode(), update_state)
        env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home)}
        for _ in range(update.TRIES + 1):
            done = subprocess.run([sys.executable, str(second / "Spedicus.py"), "--no-browser", "--model", "fake", "--ollama", self.net.address,
                                   "--port", str(self.port)], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, update.NOT_ITS_FAULT, done.stderr)
            self.assertIn("open already", done.stderr)
        state = json.loads(update_state.read_text(encoding="utf-8"))
        self.assertEqual((state["use"], state["last"], state["failed"]), ("", installed, ""))
        self.assertEqual(self.ask()["made"], 1000)  # The first one goes on.

    def test_two_cannot_share_an_address(self):
        with Server(("127.0.0.1", 0), BaseHTTPRequestHandler) as first, self.assertRaises(OSError):
            Server(first.server_address, BaseHTTPRequestHandler).server_close()

    def test_a_git_checkout_is_left_alone_but_can_load_a_save_file(self):
        (self.folder / ".git").mkdir()
        self.release(B)
        state = self.start()
        self.ask(body={"do": "check"})
        self.ask(body={"do": "update"})
        state = self.until(lambda s: not s["doing"])
        self.assertEqual((state["git"], state["newer"], state["made"]), (True, None, 1000))
        self.ask("/api/save", {})
        self.ask("/api/load", self.ask("/api/save"), "application/octet-stream")
        self.after(state["run"])
        self.assertIn("Your save file is loaded", self.said())
        self.assertFalse((self.home / ".spedicus" / "program").exists())

    @unittest.skipIf(sys.platform == "win32", "Windows gives Ctrl+C to the whole window.")
    def test_ctrl_c_while_a_new_version_loads_is_not_a_failure(self):
        state = self.start()
        self.release(B, "Slow", **{"Spedicus.py": spoiled("print('slow', flush=True), time.sleep(99)")})
        self.ask(body={"do": "check"})
        self.ask(body={"do": "update"})
        end = time.monotonic() + 40
        while "slow" not in self.said() and time.monotonic() < end:
            time.sleep(0.1)
        self.assertIn("slow", self.said())
        os.killpg(self.process.pid, signal.SIGINT)
        self.process.wait(20)
        self.assertNotIn("Going back", self.said())
        self.assertEqual(json.loads((self.home / ".spedicus/program/state.json").read_text())["use"], "b" * 12)

    def test_save_and_load(self):
        state = self.start()
        data = self.home / ".spedicus"
        self.assertTrue(self.ask("/api/state"))
        with contextlib.closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)) as conn:
            conn.request("POST", "/api/chat", '{"message": "About oaks"}', {"Content-Type": "application/json"})
            conn.getresponse().read()
        (data / "memory.json").write_text('["Likes oaks"]', encoding="utf-8")
        (self.home / "Spedicus-Library" / "Oaks.md").write_text("Acorns", encoding="utf-8")
        self.assertEqual(self.ask("/api/save", {"page": {"look": {"mode": "light"}}}), {"left": 0})
        file = self.ask("/api/save")
        self.ask("/api/delete-all", {})
        (data / "memory.json").write_text('["Likes elms"]', encoding="utf-8")
        (self.home / "Spedicus-Library" / "Elms.md").write_text("Tall", encoding="utf-8")
        (self.home / "Spedicus-Library" / "photo.xyz").write_text("not a note", encoding="utf-8")
        self.ask("/api/load", file, "application/octet-stream")
        self.after(state["run"])
        self.assertEqual([c["title"] for c in self.ask("/api/state")["chats"]], ["About oaks"])
        self.assertEqual(json.loads((data / "memory.json").read_text()), ["Likes oaks"])
        self.assertEqual({p.name for p in (self.home / "Spedicus-Library").iterdir() if p.is_file()}, {"Oaks.md", "photo.xyz"})
        self.assertFalse((data / "loading").exists() or (data / "loading.part").exists())
        copy, = (data / "saves").glob("* before loading.zip")
        with zipfile.ZipFile(copy) as z:
            self.assertEqual(json.loads(z.read("home/memory.json")), ["Likes elms"])
            self.assertIn("library/Elms.md", z.namelist())


class SaveFileTests(Base):
    def setUp(self):
        super().setUp()
        self.home, self.library = self.root / "home", self.root / "library"
        self.library.mkdir()
        self.chats = Chats(self.home / "chats.db")
        self.chat = self.chats.save(None, "Trees", [{"role": "user", "content": "hi"}], [{"role": "user", "text": "hi"}])
        for name, text in {"memory.json": '["a"]', "world/world.json": '{"name": "Glimmer"}', "world/self.json": '{"lessons": ["b"]}',
                           "feedback.jsonl": '{"good": true}\n{"cut o', "youtube.json": '{"secret": 1}', "guest-code.txt": "code",
                           "addons/big/x.json": "{}", "world/world-damaged.json": "{oops"}.items():
            savefile.put(text.encode(), self.home / name)
        savefile.put(b"glTF rest", self.home / "world/models/ab12.glb")
        savefile.put(json.dumps([{"word": "flint", "means": "A stone.", "looks": "gray", "page": "", "seen": "flint-1.seen", "drawn": "", "about": [""], "thing": True}]).encode(),
                     self.home / "words/words.json")
        savefile.put(b"\xff\xd8\xff photo", self.home / "words/flint-1.seen")
        savefile.put("Ünï".encode(), self.library / "Sub" / "Nöte.md")
        savefile.put(b"x", self.library / "photo.jpg")
        self.file = self.root / "save.zip"

    def test_what_is_in_it_and_back(self):
        self.assertEqual(savefile.save(self.home, self.library, self.file, {"look": {"hue": 5}}), 1)
        with zipfile.ZipFile(self.file) as z:
            self.assertEqual(set(z.namelist()), {
                "spedicus.json", "chats.jsonl", "home/memory.json", "home/world/world.json", "home/world/self.json", "home/feedback.jsonl",
                "home/world/models/ab12.glb", "home/words/words.json", "home/words/flint-1.seen", "library/Sub/Nöte.md", "damaged/world/world-damaged.json"})
            self.assertEqual(z.read("home/feedback.jsonl"), b'{"good": true}\n')
        other, notes = self.root / "other", self.root / "notes"
        self.assertEqual(savefile.unpack(self.file, other, notes), {"look": {"hue": 5}})
        self.assertFalse(savefile.finish(other, notes))  # Not accepted yet.
        savefile.unpack(self.file, other, notes)
        savefile.put(b'["old"]', other / "memory.json")
        savefile.put(b'[]', other / "suggestions.json")
        savefile.accept(other, notes)
        with mock.patch.object(savefile, "put", side_effect=[None, OSError("The power fails")]), self.assertRaises(OSError):
            savefile.finish(other, notes)
        self.assertTrue(savefile.finish(other, notes))
        self.assertEqual(Chats(other / "chats.db").load(self.chat), self.chats.load(self.chat))
        self.assertEqual(json.loads((other / "memory.json").read_text()), ["a"])
        self.assertFalse((other / "suggestions.json").exists())
        self.assertEqual((other / "words/flint-1.seen").read_bytes(), b"\xff\xd8\xff photo")
        self.assertEqual((notes / "Sub" / "Nöte.md").read_text(encoding="utf-8"), "Ünï")
        self.assertFalse(savefile.finish(other, notes))

    def test_one_bad_thing_does_not_make_the_rest_useless(self):
        with contextlib.closing(sqlite3.connect(self.home / "chats.db")) as db, db:
            db.execute("INSERT INTO chats VALUES ('aa', 'cut off', '', 1, '[{\"ro', '[]')")
        savefile.put(b"", self.home / "world/models/cut.glb")
        savefile.put(b"", self.home / "boss.json")
        os.utime(self.library / "Sub" / "Nöte.md", (0, 0))  # Before 1980, which a zip cannot say.
        savefile.save(self.home, self.library, self.file)
        with zipfile.ZipFile(self.file) as z:
            self.assertLessEqual({"damaged/chats.jsonl", "damaged/world/models/cut.glb", "damaged/boss.json"}, set(z.namelist()))
        other, notes = self.root / "other", self.root / "notes"
        savefile.unpack(self.file, other, notes)
        savefile.accept(other, notes)
        self.assertTrue(savefile.finish(other, notes))
        self.assertEqual([c["title"] for c in Chats(other / "chats.db").list()], [c["title"] for c in self.chats.list() if c["id"] != "aa"])
        self.assertTrue((notes / "Sub" / "Nöte.md").exists())

    def test_what_was_added_after_the_copy_stays(self):
        savefile.save(self.home, self.library, self.file)
        savefile.put(b"old", self.library / "Old.md")
        savefile.unpack(self.file, self.home, self.library)
        savefile.accept(self.home, self.library)
        savefile.put(b"new", self.library / "New.md")  # Spedicus was not started again at once.
        self.assertTrue(savefile.finish(self.home, self.library))
        self.assertEqual([(self.library / n).exists() for n in ("Old.md", "New.md")], [False, True])

    def test_a_full_disk(self):
        savefile.save(self.home, self.library, self.file)
        with mock.patch.object(savefile.shutil, "copyfileobj", side_effect=OSError(28, "No space left on device")):
            with self.assertRaisesRegex(savefile.SaveError, "No space left"):  # Not that the file is damaged.
                savefile.unpack(self.file, self.home, self.library)
            with self.assertRaises(OSError):
                savefile.put(self.file, self.root / "copy")
        self.assertFalse((self.root / "copy.tmp").exists())
        savefile.unpack(self.file, self.home, self.library)
        with mock.patch.object(savefile.shutil, "disk_usage", return_value=mock.Mock(free=1000)), self.assertRaisesRegex(savefile.SaveError, "too full"):
            savefile.accept(self.home, self.library)
        self.assertFalse(savefile.finish(self.home, self.library))
        self.assertFalse((self.home / "loading.part").exists())

    def test_chats_from_a_newer_version(self):
        with contextlib.closing(sqlite3.connect(self.home / "chats.db")) as db, db:
            db.execute("ALTER TABLE chats ADD COLUMN mood TEXT")
        new = self.chats.save(None, "", [{"role": "user", "content": "hi"}], [{"role": "user", "text": "hi"}])
        self.assertIn(new, [c["id"] for c in self.chats.list()])

    def test_a_bent_file_is_always_called_damaged(self):
        savefile.save(self.home, self.library, self.file)
        whole = self.file.read_bytes()
        for place in range(0, len(whole), 7):
            self.file.write_bytes(whole[:place] + bytes([whole[place] ^ 0x55]) + whole[place + 1:])
            with contextlib.suppress(savefile.SaveError):  # And nothing else.
                savefile.unpack(self.file, self.home, self.library)

    def refused(self, **files):
        """A save file with these entries is refused, and changes nothing."""
        savefile.save(self.home, self.library, self.file)
        with zipfile.ZipFile(self.file) as z:
            whole = {n: z.read(n) for n in z.namelist()}
        whole.update(files)
        self.file.write_bytes(pack(whole, top=""))
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with self.assertRaises(savefile.SaveError) as said:
            savefile.unpack(self.file, self.home, self.library)
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}, before)
        return str(said.exception)

    def test_bad_files_are_refused(self):
        for name in ("library/../../evil.md", "/evil.md", "library/C:/evil.md", "library/a\\..\\b.md", "library/con.md", "library/a./b.md",
                     "home/youtube.json", "home/addons/x.json", "library/evil.exe", "evil.txt", "home/chats.db", "home/world/models/a/b.glb"):
            self.assertIn("does not belong", self.refused(**{name: b"{}"}), name)
        for name, data in {"home/memory.json": b'[1]', "home/boss.json": b'{"rules": []}', "home/world/world.json": b"[]",
                           "home/feedback.jsonl": b"no\n", "home/words/words.json": b'[{"word": "a", "means": "", "looks": "", "page": "", "seen": "../x.png", "drawn": "", "about": [], "thing": true}]',
                           "home/world/self.json": b"[" * 100_000}.items():
            self.assertIn("damaged", self.refused(**{name: data}), name)
        self.assertIn("3D model", self.refused(**{"home/world/models/a.glb": b"MZ"}))
        self.assertIn("newer", self.refused(**{"spedicus.json": b'{"spedicus": "save file", "format": 99}'}))
        self.assertIn("not a save file", self.refused(**{"spedicus.json": b'[]'}))
        for chat in ({"id": "x"}, {"id": "ab", "title": "t", "folder": "", "updated": 1, "messages": "[]", "shown": "[]"}, [], 5):
            self.assertIn("damaged", self.refused(**{"chats.jsonl": json.dumps(chat).encode()}))
        savefile.save(self.home, self.library, self.file)
        with mock.patch.object(savefile, "MAX_FILES", 3), self.assertRaisesRegex(savefile.SaveError, "too large"):
            savefile.unpack(self.file, self.home, self.library)
        self.file.write_bytes(b"PK nonsense")
        with self.assertRaises(savefile.SaveError):
            savefile.unpack(self.file, self.home, self.library)

    def test_a_note_cannot_go_through_a_link(self):
        try:
            (self.library / "link").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("No links here.")
        self.assertIn("outside", self.refused(**{"library/link/evil.md": b"x"}))

    def test_saving_while_chats_are_written(self):
        busy = sqlite3.connect(self.home / "chats.db", timeout=10)
        with contextlib.closing(busy):
            busy.execute("INSERT INTO chats VALUES ('ff', 'half', '', 1, '[]', '[]')")  # Not finished.
            savefile.save(self.home, self.library, self.file)
            busy.rollback()
        with zipfile.ZipFile(self.file) as z:
            self.assertEqual(len(z.read("chats.jsonl").splitlines()), 1)

    def test_only_the_last_automatic_copies_stay(self):
        for number in range(8):
            savefile.put(b"", self.home / "saves" / f"2026-01-0{number + 1} 10.00.00 before an update.zip")
        savefile.put(b"", self.home / "saves" / "2020-01-01 10.00.00 before loading.zip")
        savefile.automatic(self.home, "before an update")
        self.assertEqual(sorted(p.name[:10] for p in (self.home / "saves").iterdir()),
                         ["2020-01-01", "2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08"])


class FetchTests(unittest.TestCase):
    def fetched(self, data):
        with mock.patch.object(update, "_get", return_value=data):
            return update.fetch(A[0])

    def test_strange_downloads_are_refused(self):
        self.assertEqual(self.fetched(pack({"a/b.py": b"1"}, A[0])), {"a/b.py": b"1"})
        for name in ("../evil.py", "..\\\\evil.py", "a/../../evil.py", "C:/evil.py", "nul") + (() if sys.platform == "win32" else ("a\\b.py",)):  # Windows itself reads that as a/b.py.
            with self.assertRaises(update.UpdateError):
                self.fetched(pack({name: b"1"}, A[0]))
        for data in (pack({"a.py": b"1"}, B[0]), pack({"a.py": b"1"}, A[0])[:-60], b"<html>"):
            with self.assertRaises(update.UpdateError):
                self.fetched(data)
        with mock.patch.object(update, "MAX_PROGRAM", 3), self.assertRaises(update.UpdateError):
            self.fetched(pack({"a.py": b"12345"}, A[0]))

    def test_what_is_new(self):
        def commit(sha, message, date="2026-01-02T00:00:00Z"):
            return {"sha": sha * 40, "commit": {"message": message, "committer": {"date": date}}}
        news = [commit("c", "Merge pull request #3 from x/y\n\nA <b>title</b>"), commit("e", "Small step"), commit("b", "Squashed (#2)"), commit("a", "Old")]
        with mock.patch.object(update, "_get", return_value=json.dumps(news).encode()):
            self.assertEqual(update.newest("a" * 40, 5)["news"], ["A <b>title</b>", "Squashed"])
            self.assertIsNone(update.newest("c" * 40, 5))
            self.assertIsNone(update.newest("f" * 40, 9e9))  # Newer than GitHub has.
            self.assertTrue(update.newest("", 0))
        for wrong in (b"{}", b"[]", b"no", b'[{"sha": "x"}]'):
            with mock.patch.object(update, "_get", return_value=wrong), self.assertRaises(update.UpdateError):
                update.newest("", 0)

    def test_another_website_is_refused(self):
        reply = mock.MagicMock(url="https://evil.example/x")
        reply.__enter__.return_value = reply
        with mock.patch.object(urllib.request, "urlopen", return_value=reply), self.assertRaises(update.UpdateError):
            update._get(update.NEWS, 10)

    def test_the_addresses(self):
        for address in (update.NEWS, update.ZIP):
            self.assertRegex(address.format(update.NAMES[-1]), r"^https://(api|codeload)\.github\.com/(repos/)?WiffCoil/Arbor-AI/")

    def test_the_old_and_the_new_name_of_the_project_both_work(self):
        for known, tries in (("Spedicus-AI", 1), ("Arbor-AI", 2)):
            asked = []

            def opens(request, timeout):
                asked.append(request.full_url)
                if known not in request.full_url:
                    raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)
                reply = mock.MagicMock(url=request.full_url)
                reply.__enter__.return_value = reply
                reply.read.return_value = b"[]"
                return reply
            with mock.patch.object(urllib.request, "urlopen", opens):
                self.assertEqual(update._get(update.NEWS, 10), b"[]")
            self.assertEqual(len(asked), tries)
        with mock.patch.object(urllib.request, "urlopen", side_effect=urllib.error.HTTPError("x", 403, "Busy", {}, None)) as busy:
            with self.assertRaisesRegex(update.UpdateError, "busy"):
                update._get(update.NEWS, 10)
            self.assertEqual(busy.call_count, 1)  # Only a name that is not there is a reason to try the other.


    def test_a_downloaded_zip_says_which_version_it_is(self):
        try:
            data = subprocess.run(["git", "archive", "--format=zip", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("This is not a git checkout.")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertRegex(z.read("spedicus/agent/version.txt").decode(), r"^[0-9a-f]{40} \d+\s*$")
            self.assertIn(b"goto run\r\n", z.read("Spedicus.cmd"))
            self.assertTrue(update.NEEDED <= set(z.namelist()))


class DoorTests(ServerTests):
    test_chat_and_state = test_other_websites_are_refused = test_bad_requests = None

    def test_only_the_page_may_ask(self):
        ours = f"http://127.0.0.1:{self.port}"
        for path in ("/api/update", "/api/save"):
            self.assertEqual(self.request("POST", path, "{}")[0], 403)
        self.assertEqual(self.request("POST", "/api/load", "x", Content_Type="application/octet-stream")[0], 403)
        with mock.patch.object(self.server.updates, "git", False), mock.patch.object(update, "_get", side_effect=update.UpdateError("Could not reach GitHub.")):
            self.assertEqual(self.request("POST", "/api/update", '{"do": "check"}', Origin=ours), (400, '{"error": "Could not reach GitHub."}'))
        self.agent.reset(private=True)
        status, said = self.request("POST", "/api/update", '{"do": "update"}', Origin=ours)
        self.assertEqual(status, 400)
        self.assertIn("private chat", said)
        self.agent.reset()

    def test_an_answer_is_not_cut_off(self):
        updates = self.server.updates
        self.assertTrue(updates.desk.take())
        updates.end, changed = mock.Mock(), []
        updates.begin("x", updates.restart, "before an update", lambda: changed.append(1))
        time.sleep(1.5)
        self.assertEqual((changed, updates.doing), ([], "Waiting until Spedicus is done with its work…"))
        updates.desk.leave()
        end = time.monotonic() + 15
        with mock.patch.object(update.os, "_exit"):
            while not updates.end.called and time.monotonic() < end:
                time.sleep(0.05)
        self.assertEqual((changed, updates.restarting), ([1], True))


if __name__ == "__main__":
    unittest.main()
