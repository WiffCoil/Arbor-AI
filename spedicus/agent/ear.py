"""Hearing: what is said into the microphone becomes text on this computer, and nothing is sent anywhere.

The program is sherpa-onnx, and the model is Parakeet by NVIDIA (license CC BY 4.0), which knows English.
"""
import json
import queue
import re
import subprocess
import tempfile
import threading
from pathlib import Path

from . import addons

IDLE = 300  # Seconds after the last sentence. Then the memory that listening takes, about 1 GB, is free again.
# His name is not a word that any model knows.
NAME = re.compile(r"\b(?:spartacus|sp[aeiy]+d{0,2}t{0,2}[iey][ck]+[aeou]s)\b", re.I)


class EarError(Exception):
    pass


class Ear:
    worker = Path(__file__).with_name("ear_worker.py")
    needs = ("ear", "ear-model")  # Add-ons. The first one holds the Python packages.
    does = "listening"

    def __init__(self, box):
        self.box, self.program, self.said = box, None, None
        self.lock, self.stopping, self.sleep = threading.Lock(), threading.Event(), None

    def _start(self):
        if self.program and self.program.poll() is None:
            return
        try:
            parts = [addons.get(self.box.home, name, self.stopping, self.box.online) for name in self.needs]
        except addons.AddonError as exc:
            raise EarError(str(exc)) from exc
        self.notes = tempfile.TemporaryFile()
        self.program = subprocess.Popen(
            [addons._python(parts[0]), "-X", "utf8", self.worker, *parts], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=self.notes, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW if addons.WINDOWS else 0)
        self.said = queue.Queue()

        def read(program, said):
            for line in program.stdout:
                said.put(line)
            said.put(None)
        threading.Thread(target=read, args=(self.program, self.said), daemon=True).start()
        self._answer(90)

    def _answer(self, seconds):
        try:
            line = self.said.get(timeout=seconds)
        except queue.Empty:
            self._end()
            raise EarError(f"The {self.does} program did not answer in {seconds} seconds.") from None
        if line is None:
            self.notes.seek(0)
            why = self.notes.read().decode("utf-8", "replace").strip()[-300:]
            self._end()
            raise EarError(f"The {self.does} program stopped. It said: {why or 'nothing'}")
        answer = json.loads(line)
        if "error" in answer:
            raise EarError(answer["error"])
        return answer

    def _end(self):
        if self.program:
            self.program.kill()
            self.program.wait()
            self.program.stdin.close()
            self.program = None
            self.notes.close()

    def _later(self):
        """Fall asleep when nobody talks any more."""
        if self.sleep:
            self.sleep.cancel()
        self.sleep = threading.Timer(IDLE, self.close)
        self.sleep.daemon = True
        self.sleep.start()

    def ready(self):
        """Fetch and start what is needed. The first time this takes minutes."""
        with self.lock:
            self._start()
            self._later()

    def hear(self, sound):
        """The words in a WAV file, given as bytes."""
        with self.lock:
            self._start()
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
                file = Path(temp) / "said.wav"
                file.write_bytes(sound)
                self.program.stdin.write(f"{file}\n")
                self.program.stdin.flush()
                text = self._answer(60)["text"]
            self._later()
            return NAME.sub("Spedicus", text)

    def close(self):
        with self.lock:
            self._end()
