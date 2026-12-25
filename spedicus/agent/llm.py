"""Talk to a model served by Ollama on this computer."""
import http.client
import json
import socket
import time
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
        self.keep = 5  # Minutes that the model stays on the graphics card after an answer.
        self.layers = None  # How much of the model goes on the graphics card: None is as Ollama likes, 0 is nothing.
        self.before = None  # Called when the model has to be loaded; see graphics.py.
        self.until = 0  # Until when the model is surely loaded.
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
        if self.before and time.monotonic() > self.until:
            self.before()
        body = {"model": self.model, "messages": messages, "tools": tools,
                "stream": True, "think": think, "keep_alive": f"{self.keep}m",
                "options": {"num_ctx": self.context, **SAMPLING}}
        if self.layers is not None:
            body["options"]["num_gpu"] = self.layers
        if shape:
            body["format"] = shape
        if limit:
            body["options"]["num_predict"] = limit
        if steady:  # The same question gets the same answer.
            body["options"]["temperature"] = 0
        for item in self._stream("POST", "/api/chat", body):
            if item.get("done"):
                self.until = time.monotonic() + self.keep * 60 - 10
                if item.get("eval_count", 0) > 5 and item.get("eval_duration"):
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

    def version(self):
        """Ollama's version, or "" if it does not answer."""
        try:
            return next((str(item.get("version", "")) for item in self._stream("GET", "/api/version", timeout=5)), "")
        except ModelError:
            return ""

    def running(self):
        try:
            return bool(list(self._stream("GET", "/api/version", timeout=5)))
        except ModelError:
            return False

    def loaded(self):
        """The models in memory now: {name: (bytes in all, bytes on the graphics card)}."""
        try:
            return {m.get("name"): (m.get("size") or 0, m.get("size_vram") or 0)
                    for item in self._stream("GET", "/api/ps", timeout=5) for m in item.get("models") or []}
        except ModelError:
            return {}

    def unload(self, model=None):
        """Free the memory a model is using. Does nothing if it is not loaded."""
        model = model or self.model
        if model == self.model:
            self.until = 0
        try:
            loaded = self.loaded()
            if model in loaded or f"{model}:latest" in loaded:
                for _ in self._stream("POST", "/api/generate",
                                      {"model": model, "keep_alive": 0}, timeout=15):
                    pass
        except ModelError:
            pass

    def on_graphics_card(self):
        """True if the loaded model is entirely on the graphics card, False if any
        of it runs on the (much slower) processor, None if that is not known."""
        for name, (size, vram) in self.loaded().items():
            if name in (self.model, f"{self.model}:latest") and size:
                return vram >= 0.99 * size
        return None

    def can_see(self):
        """True if the model understands pictures."""
        return any("vision" in (item.get("capabilities") or [])
                   for item in self._stream("POST", "/api/show", {"model": self.model}, timeout=15))

    def models(self):
        """The names of all models that the server has."""
        return sorted({m["name"] for item in self._stream("GET", "/api/tags", timeout=10) for m in item.get("models") or []})

    def installed(self, model=None):
        model = model or self.model
        names = self.models()
        return model in names or f"{model}:latest" in names

    def pull(self, model=None):
        yield from self._stream("POST", "/api/pull", {"model": model or self.model})
