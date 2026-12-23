"""The chat page and its local server."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).with_name("page.html")
MAX_REQUEST = 1_000_000


def make_server(agent, port=7860):
    busy = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, status, body, kind="application/json"):
            raw = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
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

        def do_GET(self):
            if not self._from_our_page():
                return
            if self.path == "/":
                self._send(200, PAGE.read_bytes(), "text/html")
            elif self.path == "/api/state":
                self._send(200, {
                    "model": agent.llm.model, "folder": str(agent.toolbox.folder),
                    "online": agent.toolbox.online,
                    "busy": busy.locked(),
                    "speed": agent.llm.speed, "on_card": agent.llm.on_graphics_card(),
                    "messages": list(agent.shown)})
            else:
                self._send(404, {"error": "Not found"})

        def do_POST(self):
            if not self._from_our_page():
                return
            if self.headers.get_content_type() != "application/json":
                return self._send(415, {"error": "Expected JSON"})
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 <= size <= MAX_REQUEST:
                    return self._send(413, {"error": "That message is too long."})
                data = json.loads(self.rfile.read(size) or b"{}")
                text = data.get("message", "")
                if not isinstance(text, str):
                    raise ValueError
            except (ValueError, AttributeError):
                return self._send(400, {"error": "Bad request"})

            if self.path == "/api/stop":
                agent.stop()
                return self._send(200, {})
            if self.path not in ("/api/chat", "/api/new", "/api/feedback"):
                return self._send(404, {"error": "Not found"})
            if not busy.acquire(blocking=False):
                return self._send(409, {"error": "Spedicus is still working. Stop it first."})
            try:
                if self.path == "/api/new":
                    agent.reset()
                    self._send(200, {})
                elif self.path == "/api/feedback":
                    try:
                        agent.feedback(data.get("good") is True, text)
                        self._send(200, {})
                    except ValueError as exc:
                        self._send(400, {"error": str(exc)})
                elif not text.strip():
                    self._send(400, {"error": "Empty message"})
                else:
                    self._chat(text, {"always": True, "never": False}.get(data.get("think"), "auto"))
            finally:
                busy.release()

        def _chat(self, text, think):
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            watching = True
            for event in agent.ask(text, think):
                if not watching:
                    continue  # Let the agent finish stopping cleanly.
                try:
                    self.wfile.write(json.dumps(event).encode() + b"\n")
                    self.wfile.flush()
                except OSError:  # The page was closed, so nobody can press Stop.
                    watching = False
                    agent.stop()

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
