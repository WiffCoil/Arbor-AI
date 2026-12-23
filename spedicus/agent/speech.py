"""Spedicus's funny voices, made on this computer. speech_worker.py does the speaking."""
import json
import subprocess
import sys
import threading
from pathlib import Path

from . import addons, guard

# What each is called and how it is made: a Kokoro voice, and what is done to it.
VOICES = {
    "sprocket": {"name": "Sprocket", "about": "a cheerful little robot", "voice": "am_puck", "speed": 1.05, "pitch": 1.14, "metal": 0.45},
    "fizzlewick": {"name": "Fizzlewick", "about": "a tiny old wizard", "voice": "bm_fable", "speed": 0.95, "pitch": 1.24, "shaky": 0.012},
    "grumble": {"name": "Captain Grumble", "about": "a grumpy old captain", "voice": "bm_george", "speed": 0.98, "pitch": 0.86, "rough": 1.5},
    "bolt": {"name": "Max Bolt", "about": "a cartoon hero", "voice": "am_fenrir", "speed": 1.08, "pitch": 0.94, "low": 1.5, "high": 1.4},
    "pip": {"name": "Pip", "about": "a mouse with big plans", "voice": "af_bella", "speed": 1.05, "pitch": 1.32},
    "sam": {"name": "Sam", "about": "no tricks, just a good voice", "voice": "am_michael", "speed": 1.05},
}
SUGGESTED = "sprocket"
MOST = 1000  # Characters at a time.
IDLE = 300  # Seconds after which the voice program is closed, to free its memory.
SLOW = 90


class SpeechError(Exception):
    pass


class Speech:
    def __init__(self, toolbox):
        self.box, self.lock = toolbox, threading.Lock()
        self.process = self.closing = self.installing = None
        self.problem = ""

    def folder(self):
        """Where the voices are, or None if they are not installed."""
        try:
            return addons.get(self.box.home, "voice", threading.Event(), online=False)
        except addons.AddonError:
            return None

    def state(self):
        return {"voices": [{"id": key, "name": v["name"], "about": v["about"]} for key, v in VOICES.items()],
                "suggested": SUGGESTED, "installed": bool(self.folder()), "installing": self.busy(), "problem": self.problem}

    def busy(self):
        return bool(self.installing and self.installing.is_alive())

    def install(self):
        """Fetch the voices, in the background."""
        def work():
            try:
                addons.get(self.box.home, "voice", threading.Event(), self.box.online)
            except addons.AddonError as exc:
                self.problem = str(exc)
        if not self.busy() and not self.folder():
            self.problem = ""
            self.installing = threading.Thread(target=work, daemon=True)
            self.installing.start()

    def say(self, text, voice):
        """The text in that voice, as a WAV file."""
        how, text = VOICES.get(voice), " ".join(text.split())[:MOST]
        if not how or not text:
            raise SpeechError("There is no such voice, or nothing to say.")
        with self.lock:
            if self.closing:
                self.closing.cancel()
            process = self._program()
            guard.started.add(process.pid)
            late = threading.Timer(SLOW, process.kill)
            late.start()
            try:
                process.stdin.write(json.dumps({"text": text, **how}).encode() + b"\n")
                process.stdin.flush()
                head = json.loads(process.stdout.readline())
                sound = process.stdout.read(head.get("size", 0))
            except (OSError, ValueError) as exc:
                self._end()
                raise SpeechError("The voice program stopped. Try again.") from exc
            finally:
                late.cancel()
                guard.started.discard(process.pid)
            self.closing = threading.Timer(IDLE, self.close)
            self.closing.daemon = True
            self.closing.start()
        if "error" in head:
            raise SpeechError(f"This could not be spoken. {head['error']}")
        return sound

    def _program(self):
        """The voice program, which keeps running because it takes a while to start."""
        if not self.process or self.process.poll() is not None:
            folder = self.folder()
            if not folder:
                raise SpeechError("The voices are not installed yet. Get them in Settings.")
            self._end()
            self.process = subprocess.Popen(
                [sys.executable, "-X", "utf8", str(Path(__file__).with_name("speech_worker.py")), str(folder)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if addons.WINDOWS else 0)
        return self.process

    def _end(self):
        process, self.process = self.process, None
        if process:
            process.kill()
            process.wait()
            for pipe in (process.stdin, process.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass

    def close(self):
        with self.lock:
            self._end()
