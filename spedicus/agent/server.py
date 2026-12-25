"""The chat page and its local server."""
import datetime
import html
import json
import mimetypes
import os
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import personality, transfers
from .boss import Boss
from .ear import Ear, EarError
from .mouth import VOICES, Mouth
from .guests import Desk
from .llm import ModelError
from .savefile import MAX_BYTES, SaveError
from .transfers import Transfer
from .update import UpdateError, Updates
from .world import World
from .youtube import PostError

PAGE = Path(__file__).with_name("page.html")
FONT = PAGE.with_name("font.woff2")
WORLD, THREE = PAGE.with_name("world.html"), PAGE.with_name("three")
MAX_UPLOAD = 2_000_000_000
MAX_REQUEST = 1_000_000


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # On Windows that lets two programs answer at the same address.


def make_server(agent, port=7860, desk=None, suggestions=None, graphics=None):
    """desk and suggestions come from guests.py, if guests are let in, and graphics from graphics.py."""
    desk = desk or Desk()
    boss = Boss(agent, desk, agent.toolbox.home / "boss.json")
    world = World(agent, desk, agent.toolbox.home / "world")
    updates = Updates(agent, desk, world)
    saves, ear = agent.toolbox.home / "saves", Ear(agent.toolbox)
    mouth = Mouth(agent.toolbox)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, status, body, kind="application/json", **more):
            raw = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            for name, value in {"X_Frame_Options": "DENY", **more}.items():
                self.send_header(name.replace("_", "-"), value)
            self.end_headers()
            self.wfile.write(raw)

        def _from_our_page(self):
            """Keep other websites out: Spedicus can run commands, so only its own
            page may talk to it. This guards the door, not the agent."""
            port = self.server.server_address[1]
            ours = {f"127.0.0.1:{port}", f"localhost:{port}"}
            origin = self.headers.get("Origin")
            if self.headers.get("Host") in ours and (
                    origin is None or origin in {f"http://{h}" for h in ours}):
                return True
            self._send(403, {"error": "Only Spedicus's own page can use this."})
            return False

        def _send_file(self, path, **more):
            """Send a video, or the part of it that the player asks for."""
            try:
                file = open(path, "rb")
            except OSError:
                return self._send(404, {"error": "That file is gone."})
            with file:
                size = file.seek(0, 2)
                part = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
                first = int(part[1]) if part else 0
                last = min(int(part[2]) if part and part[2] else size - 1, size - 1)
                if first > last:
                    return self._send(416, {"error": "There is no such part."})
                self.send_response(206 if part else 200)
                self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(last - first + 1))
                if part:
                    self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
                for name, value in more.items():
                    self.send_header(name.replace("_", "-"), value)
                self.end_headers()
                file.seek(first)
                left = last - first + 1
                try:
                    while left and (piece := file.read(min(left, 1 << 18))):
                        self.wfile.write(piece)
                        left -= len(piece)
                except OSError:
                    pass  # The player has seen enough.

        def _state(self):
            self._send(200, {
                "model": agent.llm.model, "folder": str(agent.toolbox.folder),
                "voices": {name: about[:2] for name, about in VOICES.items()}, "online": agent.toolbox.online, "busy": desk.lock.locked() and not desk.guest,
                "suggestions": suggestions.list() if suggestions else [],
                "speed": agent.llm.speed, "on_card": agent.llm.on_graphics_card(),
                "chat": agent.chat, "private": agent.toolbox.private, "manner": agent.manner, "chat_folder": agent.folder, "messages": list(agent.shown), "leak": agent.leak, "youtube": agent.toolbox.youtube.connected,
                "chats": agent.chats.list() if agent.chats else []})

        def do_GET(self):
            if not self._from_our_page():
                return
            url = urlsplit(self.path)
            if url.path == "/":
                self._send(200, PAGE.read_bytes(), "text/html")
            elif url.path == "/api/state":
                self._state()
            elif url.path == "/world":  # It shows 3D models made by strangers, so it may load nothing from elsewhere.
                self._send(200, WORLD.read_bytes(), "text/html", X_Frame_Options="SAMEORIGIN", Content_Security_Policy="default-src 'none'; script-src 'self' "
                           "'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self' blob: data:")
            elif url.path.startswith("/three/"):  # The drawing library Three.js.
                name = url.path[len("/three/"):]
                file = next((f for f in THREE.rglob("*.js") if f.relative_to(THREE).as_posix() == name), None)
                self._send(200, file.read_bytes(), "text/javascript") if file else self._send(404, {"error": "Not found"})
            elif url.path == "/api/world":
                self._send(200, world.view(parse_qs(url.query).get("have", [""])[0]))
            elif url.path == "/api/world/model":
                file = world.model(parse_qs(url.query).get("id", [""])[0])
                try:
                    self._send(200, file.read_bytes(), "model/gltf-binary")
                except (AttributeError, OSError):
                    self._send(404, {"error": "Not found"})
            elif url.path == "/api/update":
                self._send(200, updates.state())
            elif url.path == "/api/transfers":
                self._send(200, transfers.view())
            elif url.path == "/api/graphics" and graphics:
                try:
                    self._send(200, self._card())
                except Exception as exc:  # The page shows it. An empty page would say nothing.
                    self._send(500, {"error": f"Looking at the graphics card failed: {type(exc).__name__}: {exc}"})
            elif url.path == "/api/save":
                self._send_file(saves / "outgoing.zip", Cache_Control="no-store",
                                Content_Disposition=f'attachment; filename="Spedicus save {datetime.date.today()}.zip"')
            elif url.path == "/api/boss":
                state = boss.state()
                which = parse_qs(url.query).get("id", [""])[0]
                if which:  # A bot looks whether the owner has answered.
                    state = next((d for d in state["decisions"] if d["id"] == which), None)
                self._send(200 if state else 404, state or {"error": "That decision is no longer there."})
            elif url.path == "/youtube":  # Back from Google's sign-in page.
                query = parse_qs(url.query)
                try:
                    agent.toolbox.youtube.finish(query.get("state", [""])[0], query.get("code", [""])[0])
                    text = "YouTube is connected. You can close this tab and go back to Spedicus."
                except PostError as exc:
                    text = str(exc)
                self._send(200, f"<!doctype html><title>Spedicus</title><p style='font:18px system-ui;margin:15vh auto;"
                                f"max-width:34em;padding:0 20px'>{html.escape(text)}</p>".encode(), "text/html")
            elif url.path == "/file":
                # Only files that Spedicus made and showed in a chat.
                path = parse_qs(url.query).get("path", [""])[0]
                if path in {m["path"] for m in list(agent.shown) if m["role"] == "file"} or (
                        agent.chats and any(m["path"] == path for m in agent.chats.made())):
                    # A page that it made gets no scripts, no internet and no way to use this server.
                    self._send_file(Path(path), **({"Content_Security_Policy": "sandbox allow-popups; default-src 'none'; img-src data:; "
                                                    "style-src 'unsafe-inline'"} if path.lower().endswith((".html", ".htm")) else {}))
                else:
                    self._send(404, {"error": "Not found"})
            elif url.path == "/api/made":
                self._send(200, agent.chats.made() if agent.chats else [])
            elif url.path == "/api/facts":
                self._send(200, agent.toolbox.facts())
            elif url.path == "/font":
                self._send_file(FONT)
            elif url.path == "/api/search" and agent.chats:
                self._send(200, agent.chats.list(parse_qs(url.query).get("q", [""])[0][:200]))
            else:
                self._send(404, {"error": "Not found"})

        def do_POST(self):
            if not self._from_our_page():
                return
            if urlsplit(self.path).path == "/api/upload":
                return self._upload()
            if urlsplit(self.path).path == "/api/load":
                return self._load()
            if urlsplit(self.path).path == "/api/hear":
                return self._hear()
            if urlsplit(self.path).path == "/api/say":
                return self._say()
            if self.headers.get_content_type() != "application/json":
                return self._send(415, {"error": "Expected JSON"})
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 <= size <= MAX_REQUEST:
                    return self._send(413, {"error": "That message is too long."})
                data = json.loads(self.rfile.read(size) or b"{}")
                text, chat, title, folder = (data.get(k, "") for k in ("message", "chat", "title", "folder"))
                if not all(isinstance(v, str) for v in (text, chat, title, folder)):
                    raise ValueError
            except (ValueError, AttributeError):
                return self._send(400, {"error": "Bad request"})

            if self.path == "/api/stop":
                agent.stop()
                return self._send(200, {})
            if self.path in ("/api/update", "/api/save"):
                return self._update(data)
            if self.path == "/api/graphics" and graphics:
                return self._graphics(data)
            if self.path == "/api/youtube":
                if not self.headers.get("Origin"):  # Not from the page, so perhaps a bot with an account of its own.
                    return self._send(403, {"error": "Only the owner can do this, on Spedicus's own page."})
                try:
                    if data.get("client"):
                        back = f"http://127.0.0.1:{self.server.server_address[1]}/youtube"
                        return self._send(200, {"address": agent.toolbox.youtube.begin(data["client"], back)})
                    agent.toolbox.youtube.disconnect()
                    return self._send(200, {})
                except PostError as exc:
                    return self._send(400, {"error": str(exc)})
            if self.path in ("/api/facts", "/api/manner"):
                try:
                    if self.path == "/api/manner":
                        personality.save(agent.toolbox.home, data.get("manner"))
                        agent.manner = data["manner"]
                        return self._send(200, {})
                    agent.toolbox.forget(data.get("forget"))
                    return self._send(200, agent.toolbox.facts())
                except ValueError as exc:
                    return self._send(400, {"error": str(exc)})
            if self.path == "/api/boss":
                return self._boss(data)
            if self.path == "/api/world":
                return self._world(data, text)
            if self.path == "/api/close":  # The page with a private chat was closed.
                if agent.toolbox.private:
                    if desk.lock.locked() and not desk.guest:
                        agent.stop()
                        ours = desk.lock.acquire(timeout=20)
                    else:
                        ours = desk.take()
                    if ours:
                        try:
                            if agent.toolbox.private:
                                agent.reset()
                        finally:
                            desk.leave()
                return self._send(200, {})
            if self.path == "/api/decide" and suggestions:
                try:
                    suggestions.decide(chat, data.get("keep") is True)
                    return self._send(200, suggestions.list())
                except ValueError as exc:
                    return self._send(400, {"error": str(exc)})
            if self.path not in ("/api/chat", "/api/feedback", "/api/new", "/api/back") and not (
                    agent.chats and self.path in ("/api/open", "/api/edit", "/api/delete", "/api/delete-all")):
                return self._send(404, {"error": "Not found"})
            if not desk.take():
                return self._send(409, {"error": "Spedicus is still working. Stop it first."})
            try:
                if self.path == "/api/chat":
                    # Never save what was typed as private, or the other way round.
                    if (data.get("private") is True) != agent.toolbox.private:
                        self._send(409, {"error": "This chat is no longer open here, so your message was "
                                                  "not sent. Reload the page to go on."})
                    elif text.strip():
                        self._chat(text, {"always": True, "never": False}.get(data.get("think"), "auto"), data.get("aloud") is True)
                    else:
                        self._send(400, {"error": "Empty message"})
                    return
                if self.path == "/api/new":
                    agent.reset(" ".join(folder.split())[:60], data.get("private") is True)
                elif self.path == "/api/feedback":
                    agent.feedback(data.get("good") is True, text)
                    return self._send(200, {})
                elif self.path == "/api/back":
                    agent.back()
                elif self.path == "/api/open":
                    agent.open(chat)
                elif self.path == "/api/edit":
                    agent.chats.edit(chat, title, folder)
                    if chat == agent.chat:
                        agent.folder = " ".join(folder.split())[:60]
                elif self.path == "/api/delete-all":
                    agent.delete()
                else:
                    agent.delete(chat)
                self._state()
            except KeyError:
                self._send(404, {"error": "That chat no longer exists."})
            except ValueError as exc:
                self._send(400, {"error": str(exc)})
            except sqlite3.Error as exc:
                self._send(500, {"error": f"The saved chats could not be used: {exc}"})
            finally:
                desk.leave()

        def _update(self, data):
            """New versions and the save file; see update.py and savefile.py."""
            if not self.headers.get("Origin"):
                return self._send(403, {"error": "Only the owner can do this, on Spedicus's own page."})
            try:
                if self.path == "/api/save":
                    page = data.get("page")
                    return self._send(200, {"left": updates.save(saves / "outgoing.zip", page if isinstance(page, dict) else {})})
                if data.get("do") == "check":
                    updates.check()
                elif data.get("do") == "update":
                    updates.begin("Downloading the new version…", updates.update, data.get("sure") is True)
                elif data.get("do") == "back":
                    updates.begin("Going back…", updates.back)
                self._send(200, updates.state())
            except (ValueError, UpdateError, SaveError) as exc:
                self._send(400, {"error": str(exc)})

        def _card(self):
            state = graphics.status()
            if world.wanted:
                state["text"].append("Its world is awake, so it also uses the card between your messages. Pause it under World.")
            return state

        def _graphics(self, data):
            """How much of the graphics card Spedicus may use; see graphics.py."""
            if not self.headers.get("Origin"):
                return self._send(403, {"error": "Only the owner can do this, on Spedicus's own page."})
            try:
                download = 0
                if data.get("free") is True:
                    if world.wanted:  # It would load the model again at once.
                        world.live(False)
                    graphics.free(desk)
                elif data.get("check") is True:
                    if world.wanted:
                        world.live(False)
                    graphics.check(desk)
                elif data.get("seen") is True:
                    graphics.seen = True
                    graphics._save()
                elif isinstance(data.get("level"), str):
                    download = graphics.set(data["level"], desk, data.get("download") is True)
                self._send(200, {**self._card(), "download": download})
            except (ValueError, OSError, ModelError) as exc:
                self._send(400, {"error": str(exc)})

        def _say(self):
            """A sentence as sound, in one of his voices. Without words: get ready."""
            size = int(self.headers.get("Content-Length") or 0)
            if not self.headers.get("Origin") or self.headers.get_content_type() != "application/json":
                return self._send(403, {"error": "Only the owner can do this, on Spedicus's own page."})
            if not 0 <= size <= 20_000:
                return self._send(413, {"error": "That is too long to say at once."})
            try:
                data = json.loads(self.rfile.read(size))
                sound = mouth.say(str(data["text"]), str(data["voice"]))
                self._send(200, sound, "audio/wav") if sound else self._send(200, {})
            except (EarError, OSError, ValueError, KeyError, TypeError) as exc:
                self._send(400, {"error": str(exc)})

        def _hear(self):
            """What the microphone of the page heard becomes text, here on this computer. Without sound: get ready."""
            size = int(self.headers.get("Content-Length") or 0)
            if not self.headers.get("Origin") or self.headers.get_content_type() != "audio/wav":
                return self._send(403, {"error": "Only the owner can do this, on Spedicus's own page."})
            if not 0 <= size <= 8_000_000:
                return self._send(413, {"error": "That was too long to write down. Say it in shorter pieces."})
            sound = self.rfile.read(size)
            try:
                self._send(200, {"text": ear.hear(sound)} if sound else (ear.ready() or {}))
            except (EarError, OSError, ValueError) as exc:
                self._send(400, {"error": str(exc)})

        def _load(self):
            """A save file from the page. Its settings come back at once, and the rest is there after the restart."""
            size, file = int(self.headers.get("Content-Length") or 0), saves / "incoming.zip"
            if not self.headers.get("Origin") or self.headers.get_content_type() != "application/octet-stream":
                return self._send(403, {"error": "Only the owner can do this, on Spedicus's own page."})
            if not 0 < size <= MAX_BYTES:
                return self._send(413, {"error": "That file is empty or far too large. Nothing was changed."})
            if updates.doing:
                return self._send(409, {"error": "Spedicus is already busy with that."})
            try:
                page = json.loads(parse_qs(urlsplit(self.path).query).get("page", ["{}"])[0])
                saves.mkdir(exist_ok=True)
                with open(file, "wb") as out:
                    self._receive(out, size)
                updates.begin("Checking the file…", updates.load, file, page if isinstance(page, dict) else {})
                self._send(200, updates.state())
            except (ValueError, OSError) as exc:
                file.unlink(missing_ok=True)
                self._send(400, {"error": str(exc)})

        def _receive(self, out, size, arrived=lambda count: None):
            while size:
                piece = self.rfile.read(min(size, 1 << 18))
                if not piece:
                    raise OSError("The file did not arrive completely.")
                out.write(piece)
                size -= len(piece)
                arrived(len(piece))

        def _world(self, data, text):
            """What the owner does in Spedicus's world."""
            try:
                if text:
                    world.hear(text, data.get("at"))
                if data.get("new") is True:
                    world.start_over()
                if isinstance(data.get("awake"), bool):
                    world.live(data["awake"])
                if isinstance(data.get("picture"), str):
                    world.picture(data.get("thing"), data["picture"])
                if isinstance(data.get("like"), bool):
                    world.rate(data.get("thing"), data["like"])
                if isinstance(data.get("forget"), str):
                    world.forget(data["forget"])
                if data.get("remove") is True:
                    world.remove(data.get("thing"))
                self._send(200, world.view(data.get("have")))
            except (ValueError, OSError) as exc:
                self._send(400, {"error": str(exc)})

        def _boss(self, data):
            """Questions from other bots, and the owner's rules and corrections."""
            texts = {k: data.get(k, "") for k in ("from", "question", "details", "rules", "id", "note", "check")}
            if not all(isinstance(v, str) for v in texts.values()):
                return self._send(400, {"error": "Bad request"})
            # Browsers say which page a request is from. This keeps a bot from approving itself by
            # mistake; a program that lies about it could change the file on disk just as well.
            if ("rules" in data or texts["id"]) and not self.headers.get("Origin"):
                return self._send(403, {"error": "Only the owner can do this, on Spedicus's own page."})
            try:
                if "rules" in data:
                    boss.set_rules(texts["rules"])
                elif "check" in data:
                    approved, why = boss.check(texts["check"], texts["question"], texts["details"])
                    return self._send(200, {"approved": approved, "why": why})
                elif texts["id"] and data.get("forget") is True:
                    boss.forget(texts["id"])
                elif texts["id"]:
                    boss.correct(texts["id"], data.get("yes") is True, texts["note"])
                else:
                    return self._send(200, boss.ask(texts["from"], texts["question"], texts["details"]))
                self._send(200, boss.state())
            except ValueError as exc:
                self._send(400, {"error": str(exc)})
            except (RuntimeError, ModelError) as exc:
                self._send(503, {"error": str(exc)})

        def _upload(self):
            """Put a file from the page into the current folder."""
            size = int(self.headers.get("Content-Length") or 0)
            name = parse_qs(urlsplit(self.path).query).get("name", [""])[0]
            if self.headers.get_content_type() != "application/octet-stream" or not name:
                return self._send(400, {"error": "Bad request"})
            if not 0 < size <= MAX_UPLOAD:
                return self._send(413, {"error": "That file is empty or larger than 2 GB."})
            if not desk.take():
                return self._send(409, {"error": "Spedicus is still working. Add the file when it is done."})
            target = agent.toolbox.free_name(name)
            try:
                if agent.toolbox.private:  # Its name is not kept either.
                    with open(target, "xb") as out:
                        self._receive(out, size)
                else:
                    with Transfer("File you added", target.name, size, "up", own=True) as shown, open(target, "xb") as out:
                        self._receive(out, size, shown.add)
            except OSError as exc:
                target.unlink(missing_ok=True)
                return self._send(500, {"error": f"Could not save the file: {exc}"})
            finally:
                desk.leave()
            self._send(200, {"name": target.name})

        def _chat(self, text, think, aloud=False):
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            watching = True
            for event in agent.ask(text, think, aloud):
                if not watching:
                    continue  # Let the agent finish stopping cleanly.
                try:
                    self.wfile.write(json.dumps(event).encode() + b"\n")
                    self.wfile.flush()
                except OSError:  # The page was closed, so nobody can press Stop.
                    watching = False
                    agent.stop()

    server = Server(("127.0.0.1", port), Handler)
    server.world, server.updates, updates.end = world, updates, server.shutdown
    return server
