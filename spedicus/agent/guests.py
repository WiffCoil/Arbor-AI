"""Let other people talk to Spedicus without giving them your computer.

Guests get their own server, page and helper. That helper has no files, commands,
internet, memories or saved chats: only a calculator, the Shared folder of the library,
and a way to suggest something to teach Spedicus. The owner decides on every suggestion.
"""
import datetime
import hmac
import json
import secrets
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .library import Library
from .loop import Agent
from .tools import LIBRARY_SPECS, SPECS, Toolbox, _spec

PAGE = Path(__file__).with_name("guest.html")
MAX_REQUEST, MAX_TEXT, MAX_WAITING, MAX_GUESTS = 20_000, 4000, 200, 30
ANSWER_SECONDS = 180
GUESSES_PER_MINUTE = 10

PROMPT = """You are Spedicus, an AI that runs on someone's own computer. You are talking to a \
guest named {name}, not to your owner. Be friendly, direct and brief.
Never lie: say plainly when you do not know something. What you learned in training is out of \
date and has gaps, so use search_library when shared notes could help.
You cannot see or change files, run programs or go online here, and you know nothing about your \
owner. If asked for those things, say so.
When the guest teaches you a fact or asks you to remember something, use suggest_note. The owner \
decides whether to keep it, so do not say that you have learned it.
Today: {today}"""


class Desk:
    """There is one model, so one conversation at a time. The owner goes first."""
    def __init__(self):
        self.lock, self.guest = threading.Lock(), None
        self.used = -1e9  # When the owner last needed the model.

    def take(self):
        """For the owner: interrupts a guest, but not the owner's own work."""
        self.used = time.monotonic()
        for _ in range(15):
            guest = self.guest
            if self.lock.acquire(timeout=1 if guest else 0):
                return True
            if not guest:
                return False
            guest.stop()
        return False

    def take_as_guest(self, agent):
        if not self.lock.acquire(timeout=20):
            return False
        self.guest = agent
        return True

    def leave(self):
        if not self.guest:
            self.used = time.monotonic()
        self.guest = None
        self.lock.release()


class Suggestions:
    """What guests would like Spedicus to know, waiting for the owner."""
    def __init__(self, path, library):
        self.path, self.library, self.lock = Path(path), library, threading.Lock()

    def list(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []

    def _write(self, items):
        draft = self.path.with_suffix(".tmp")
        draft.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        draft.replace(self.path)

    def add(self, name, title, text):
        title, text = " ".join(title.split())[:100], text.strip()[:2000]
        if not title or not text:
            raise ValueError("Give a title and the fact itself.")
        with self.lock:
            items = self.list()
            if len(items) >= MAX_WAITING:
                raise ValueError("Too many suggestions are waiting. Try again later.")
            self._write(items + [{"id": secrets.token_hex(8), "from": name, "title": title, "text": text,
                                  "time": datetime.datetime.now().isoformat(timespec="minutes")}])

    def decide(self, which, keep):
        with self.lock:
            items = self.list()
            item = next((i for i in items if i["id"] == which), None)
            if item is None:
                raise ValueError("That suggestion is no longer there.")
            if keep:
                self.library.add(item["title"], f"{item['text']}\n\nSource: a guest, {item['from']}")
            self._write([i for i in items if i["id"] != which])


class GuestToolbox(Toolbox):
    def __init__(self, home, shared, suggestions, name):
        super().__init__(home, home, library=shared, online=False)
        self.suggestions, self.name = suggestions, name
        allowed = {"math", "search_library"}
        # Toolbox.run refuses anything that is not in this list.
        self.specs = [s for s in SPECS + LIBRARY_SPECS if s["function"]["name"] in allowed] + [
            _spec("suggest_note", "Pass on something the guest taught you, for the owner to approve.",
                  ["title", "text"], title=("string", "Short title."), text=("string", "The fact."))]

    def _log(self, *args):
        pass  # Guests' conversations are not kept.

    def suggest_note(self, title, text):
        self.suggestions.add(self.name, title, text)
        return "Passed on to the owner, who will decide whether to keep it."


class GuestAgent(Agent):
    def _system(self):
        return {"role": "system", "content": PROMPT.format(
            name=self.toolbox.name, today=datetime.date.today().strftime("%A %d %B %Y"))}


def invite_code(home):
    """The code guests need. Delete the file to get a new one."""
    path = Path(home) / "guest-code.txt"
    if not path.exists():
        letters = "abcdefghjkmnpqrstuvwxyz23456789"  # Without ones that look alike.
        path.write_text("-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(3)))
    return path.read_text(encoding="utf-8").strip()


def make_guest_server(llm, desk, home, suggestions, code, host="0.0.0.0", port=7861):
    home = Path(home) / "guests"
    guests, guesses, lock = {}, [], threading.Lock()  # guests: token -> [agent, last used]

    class Handler(BaseHTTPRequestHandler):
        timeout = 30  # Seconds a connection may sit idle.

        def log_message(self, *args):
            pass

        def _send(self, status, body, kind="application/json", cookie=None):
            raw = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self._headers(kind)
            self.send_header("Content-Length", str(len(raw)))
            if cookie:
                self.send_header("Set-Cookie", f"guest={cookie}; HttpOnly; SameSite=Strict; Path=/")
            self.end_headers()
            self.wfile.write(raw)

        def _headers(self, kind):
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")

        def _guest(self):
            try:
                token = SimpleCookie(self.headers.get("Cookie", "")).get("guest")
            except CookieError:
                return None
            with lock:
                entry = guests.get(token.value) if token else None
                if entry:
                    entry[1] = time.monotonic()
                return entry and entry[0]

        def do_GET(self):
            if self.path == "/":
                self._send(200, PAGE.read_bytes(), "text/html")
            elif self.path == "/api/state":
                agent = self._guest()
                self._send(200, {"in": bool(agent), "messages": [
                    m for m in (agent.shown if agent else []) if m["role"] != "tool"]})
            else:
                self._send(404, {"error": "Not found"})

        def do_POST(self):
            origin = self.headers.get("Origin")
            if origin and origin.split("://")[-1] != self.headers.get("Host"):
                return self._send(403, {"error": "Use Spedicus's own page."})
            if self.headers.get_content_type() != "application/json":
                return self._send(415, {"error": "Expected JSON"})
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 <= size <= MAX_REQUEST:
                    return self._send(413, {"error": "That message is too long."})
                data = json.loads(self.rfile.read(size) or b"{}")
                text, title, name, given = (data.get(k, "") for k in ("message", "title", "name", "code"))
                if not all(isinstance(v, str) for v in (text, title, name, given)):
                    raise ValueError
            except (ValueError, AttributeError):
                return self._send(400, {"error": "Bad request"})
            if self.path == "/api/join":
                return self._join(name, given)
            agent = self._guest()
            if not agent:
                return self._send(401, {"error": "Enter the invite code again."})
            if self.path == "/api/stop":
                if desk.guest is agent:
                    agent.stop()
                self._send(200, {})
            elif self.path == "/api/teach":
                try:
                    suggestions.add(agent.toolbox.name, title, text)
                    self._send(200, {})
                except ValueError as exc:
                    self._send(400, {"error": str(exc)})
            elif self.path == "/api/chat":
                self._chat(agent, text)
            else:
                self._send(404, {"error": "Not found"})

        def _join(self, name, given):
            now = time.monotonic()
            with lock:
                guesses[:] = [t for t in guesses if now - t < 60]
                if len(guesses) >= GUESSES_PER_MINUTE:
                    return self._send(429, {"error": "Too many tries. Wait a minute."})
                if not hmac.compare_digest(given.strip().lower().encode(), code.encode()):
                    guesses.append(now)
                    return self._send(403, {"error": "That code is not right."})
                if len(guests) >= MAX_GUESTS:  # Make room: whoever has been quiet longest.
                    del guests[min(guests, key=lambda t: guests[t][1])]
                name = "".join(c for c in " ".join(name.split()) if c.isalnum() or c in " -'")
                name = name[:24].strip() or "Guest"
                token = secrets.token_urlsafe(32)
                box = GuestToolbox(home, suggestions.library.folder, suggestions, name)
                guests[token] = [GuestAgent(llm, box), now]
            self._send(200, {}, cookie=token)

        def _chat(self, agent, text):
            if not text.strip() or len(text) > MAX_TEXT:
                return self._send(400, {"error": f"Write between 1 and {MAX_TEXT} characters."})
            if not desk.take_as_guest(agent):
                return self._send(409, {"error": "Spedicus is busy. Try again in a minute."})
            clock = threading.Timer(ANSWER_SECONDS, agent.stop)
            clock.daemon = True
            try:
                self.send_response(200)
                self._headers("application/x-ndjson")
                self.end_headers()
                clock.start()
                watching = True
                for event in agent.ask(text, False):
                    if event["type"] in ("thinking", "tool", "result", "check", "progress") or not watching:
                        continue
                    if event["type"] == "error":
                        event = {"type": "error", "text": "Something went wrong. Try again."}
                    try:
                        self.wfile.write(json.dumps(event).encode() + b"\n")
                        self.wfile.flush()
                    except OSError:
                        watching = False
                        agent.stop()
            finally:
                clock.cancel()
                desk.leave()

    return ThreadingHTTPServer((host, port), Handler)


def shared_library(library_folder, home):
    """The part of the library that guests may search."""
    (Path(home) / "guests").mkdir(parents=True, exist_ok=True)
    return Library(Path(library_folder) / "Shared", Path(home) / "guests" / "library-index.db")
