"""What is being downloaded or uploaded now, and what was since Spedicus started. The page shows it.

It is kept in memory only: names of files are nobody's business once Spedicus is closed.
"""
import threading
import time

KEEP = 40
_all, _lock = [], threading.Lock()


class Transfer:
    """One file on its way. Use it in a `with`: leaving that says how it ended."""

    def __init__(self, title, file="", total=0, way="down", have=0, own=False):
        # own: a file that the user adds, from this computer to itself.
        self.about = {"title": title, "file": file, "way": way, "own": own}
        self.total, self.have, self.state, self.problem, self.speed = total or 0, have, "running", "", 0
        self.mark, self.began, self.ended = (time.monotonic(), have), time.time(), 0

    def at(self, have, total=None):
        """So many bytes have arrived."""
        now = time.monotonic()
        self.have, self.total = have, self.total if total is None else total
        past = now - self.mark[0]
        if have < self.mark[1]:  # It started again.
            self.mark, self.speed = (now, have), 0
        elif past >= 1:  # Smooth, because a number that jumps about cannot be read.
            speed = (have - self.mark[1]) / past
            self.speed = self.speed * 0.6 + speed * 0.4 if self.speed else speed
            self.mark = now, have

    def add(self, count):
        self.at(self.have + count)

    def checking(self):
        self.state = "checking"

    def __enter__(self):
        with _lock:
            self.id = _all[-1].id + 1 if _all else 1
            _all.append(self)
            for old in [t for t in _all if t.ended][:max(0, len(_all) - KEEP)]:
                _all.remove(old)
        return self

    def __exit__(self, kind, exc, trace):
        stopped = exc is not None and "Stopped by the user" in str(exc)
        self.state = "done" if exc is None else "stopped" if stopped else "failed"
        self.problem = "" if exc is None or stopped else str(exc)[:300]
        if exc is None:
            self.total = self.have = self.total or self.have
        self.ended = time.time()

    def view(self):
        left = self.total - self.have
        return {"id": self.id, **self.about, "have": self.have, "total": self.total, "state": self.state, "problem": self.problem, "speed": round(self.speed),
                "left": round(left / self.speed) if self.state == "running" and self.speed and left > 0 else None, "began": self.began, "ended": self.ended}


def view():
    """All of them, the newest first."""
    with _lock:
        return [t.view() for t in reversed(_all)]
