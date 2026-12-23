"""Talk to a model served by Ollama on this computer."""
import http.client
import json
import socket
from urllib.parse import urlsplit

# Low randomness suits tool use. The penalties are off because they push a model
# away from repeating itself, and exact paths and commands have to be repeated.
SAMPLING = {"temperature": 0.6, "top_p": 0.9, "top_k": 20,
            "presence_penalty": 0.0, "frequency_penalty": 0.0, "repeat_penalty": 1.0}


class ModelError(Exception):
    """The engine is not reachable, or it reported a problem."""


class Ollama:
    def __init__(self, model, url="http://127.0.0.1:11434", context=16384):
        self.model = model
        self.context = context
        parts = urlsplit(url)
        self.host, self.port = parts.hostname, parts.port or 11434
        self.speed = None  # Tokens written per second in the last reply.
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

    def chat(self, messages, tools, think=False, limit=None, shape=None, steady=False):
        """Yield pieces of the reply: dicts with thinking, content or tool_calls.
        With a shape (a JSON schema) the reply is JSON that fits it."""
        self._cancelled = False
        body = {"model": self.model, "messages": messages, "tools": tools,
                "stream": True, "think": think, "keep_alive": "1h",
                "options": {"num_ctx": self.context, **SAMPLING}}
        if shape:
            body["format"] = shape
        if limit:
            body["options"]["num_predict"] = limit
        if steady:  # The same question gets the same answer.
            body["options"]["temperature"] = 0
        for item in self._stream("POST", "/api/chat", body):
            if item.get("done") and item.get("eval_count", 0) > 5 and item.get("eval_duration"):
                self.speed = item["eval_count"] / item["eval_duration"] * 1e9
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

    def unload(self, model=None):
        """Free the memory a model is using. Does nothing if it is not loaded."""
        model = model or self.model
        try:
            loaded = {m.get("name") for item in self._stream("GET", "/api/ps", timeout=5)
                      for m in item.get("models") or []}
            if model in loaded or f"{model}:latest" in loaded:
                for _ in self._stream("POST", "/api/generate",
                                      {"model": model, "keep_alive": 0}, timeout=15):
                    pass
        except ModelError:
            pass

    def on_graphics_card(self):
        """True if the loaded model is entirely on the graphics card, False if any
        of it runs on the (much slower) processor, None if that is not known."""
        try:
            for item in self._stream("GET", "/api/ps", timeout=5):
                for m in item.get("models") or []:
                    if m.get("name") in (self.model, f"{self.model}:latest") and m.get("size"):
                        return m.get("size_vram", 0) >= 0.99 * m["size"]
        except ModelError:
            pass
        return None

    def can_see(self):
        """True if the model understands pictures."""
        return any("vision" in (item.get("capabilities") or [])
                   for item in self._stream("POST", "/api/show", {"model": self.model}, timeout=15))

    def installed(self):
        names = {m["name"] for item in self._stream("GET", "/api/tags", timeout=10)
                 for m in item.get("models") or []}
        return self.model in names or f"{self.model}:latest" in names

    def pull(self):
        yield from self._stream("POST", "/api/pull", {"model": self.model})
