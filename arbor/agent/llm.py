"""Talk to a model served by Ollama on this computer."""
import http.client
import json
import socket
from urllib.parse import urlsplit


class ModelError(Exception):
    """The engine is not reachable, or it reported a problem."""


class Ollama:
    def __init__(self, model, url="http://127.0.0.1:11434", context=16384):
        self.model = model
        self.context = context
        parts = urlsplit(url)
        self.host, self.port = parts.hostname, parts.port or 11434
        self._sock = None
        self._cancelled = False

    def _stream(self, method, path, body=None, timeout=None):
        """Yield each JSON line of a reply."""
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            conn.connect()
            conn.sock.settimeout(timeout)
            self._sock = conn.sock
            conn.request(method, path, json.dumps(body) if body else None,
                         {"Content-Type": "application/json"})
            reply = conn.getresponse()
            if reply.status != 200:
                raw = reply.read().decode("utf-8", "replace")
                try:
                    raw = json.loads(raw)["error"]
                except (ValueError, KeyError, TypeError):
                    pass
                raise ModelError(f"Ollama error {reply.status}: {raw}")
            for line in reply:
                if line.strip():
                    item = json.loads(line)
                    if "error" in item:
                        raise ModelError(f"Ollama error: {item['error']}")
                    yield item
        except (OSError, http.client.HTTPException, ValueError) as exc:
            if self._cancelled:
                return
            raise ModelError(f"Lost contact with Ollama: {exc}") from exc
        finally:
            self._sock = None
            conn.close()

    def chat(self, messages, tools, think=False):
        """Yield pieces of the reply: dicts with thinking, content or tool_calls."""
        self._cancelled = False
        body = {"model": self.model, "messages": messages, "tools": tools,
                "stream": True, "think": think, "keep_alive": "30m",
                "options": {"num_ctx": self.context}}
        for item in self._stream("POST", "/api/chat", body):
            yield item.get("message", {})

    def cancel(self):
        """Interrupt a reply from another thread."""
        self._cancelled = True
        sock = self._sock
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def running(self):
        try:
            return bool(list(self._stream("GET", "/api/version", timeout=5)))
        except ModelError:
            return False

    def installed(self):
        names = {m["name"] for item in self._stream("GET", "/api/tags", timeout=10)
                 for m in item.get("models") or []}
        return self.model in names or f"{self.model}:latest" in names

    def pull(self):
        yield from self._stream("POST", "/api/pull", {"model": self.model})
