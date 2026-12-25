"""How far a long job is, for the bar on the page.

A job tells in plain words what it is doing, such as "3. Checking the facts: line 2 of 8." This turns that into a
place between 0 and 1. How large each step is on the bar comes from how long it took on this computer the last times,
for a job of this size. Until there has been a last time, the shares are estimates and no time is named.
"""
import json
import re
import time

# For each tool: what its steps are called on the page, and a first guess of their seconds. "2" in a message is the second.
PLANS = {
    "make_short": [("Looking up the facts", 40), ("Choosing what to tell", 40), ("Writing and checking", 240), ("Recording the voice", 20),
                   ("Finding pictures", 60), ("Drawing the scenes", 90), ("Music and sounds", 10), ("Putting it together", 40), ("Checking the video", 15)],
    "write_story": [("Finding out what is true", 30), ("Planning it", 40), ("Writing", 90), ("Reading it through", 30)],
    "mend_story": [("Reading it", 20), ("Finding what does not fit", 30), ("Putting it right", 60)],
    "make_cartoon": [("Making up the story", 90), ("Choosing what to draw", 20), ("Drawing", 240), ("Directing", 150), ("Recording the voices", 20),
                     ("Timing", 2), ("Music and sounds", 10), ("Filming", 120), ("Checking the film", 15)]}
SIZE = {"write_story": ("words", 600), "practise_writing": ("rounds", 1), "make_short": ("seconds", 30), "make_cartoon": ("seconds", 45), "enlarge_picture": ("times", 4)}
STAGE = re.compile(r"^(\d+)\. ")
COUNT = re.compile(r"(\d+) of (\d+)")
FETCHING = re.compile(r"^(?:Installing|Downloading) ")


class Job:
    """One run of one tool."""

    def __init__(self, home, tool, args, clock=time.monotonic):
        self.file, self.tool, self.clock = home / "pace.json", tool, clock
        name, usual = SIZE.get(tool, ("", 1))
        try:
            self.size = max(1, float(args.get(name, usual))) / usual
        except (TypeError, ValueError):
            self.size = 1
        self.names = [name for name, _ in PLANS.get(tool, [("", 60)])]
        try:
            paces = json.loads(self.file.read_text(encoding="utf-8"))
            known = [float(s) for s in paces[tool]]
        except (OSError, ValueError, KeyError, TypeError):
            known = []
        self.known = len(known) == len(self.names)
        self.takes = [max(1.0, s * self.size) for s in (known if self.known else [s for _, s in PLANS.get(tool, [("", 60)])])]
        self.spent = [0.0] * len(self.names)
        self.ahead = 1.0  # How much of the step the page may fill by itself until the next message.
        self.step, self.inside, self.part, self.fetching, self.since = 0, 0.0, 0.0, False, clock()

    def _tick(self):
        now = self.clock()
        if not self.fetching:  # A download says how fast the internet is, not this computer.
            self.spent[self.step] += now - self.since
        self.since = now

    def _place(self, step, inside):
        return (sum(self.takes[:step]) + self.takes[step] * inside) / sum(self.takes)

    def hears(self, text):
        """What the job says now. Returns what the page needs to draw the bar."""
        self._tick()
        self.fetching = bool(FETCHING.match(text))
        if not self.fetching:
            stage = STAGE.match(text)
            if stage and len(self.names) > 1:
                step = min(int(stage[1]), len(self.names)) - 1
                if step != self.step:
                    self.step, self.inside, self.ahead = step, 0.0, 1.0
            count = COUNT.search(text)
            if count and int(count[2]):
                # "The script has 8 of 30 seconds" is what is there. "Line 3 of 8" is what comes now.
                done = int(count[1]) - (0 if " has " in text else 1)
                self.inside, self.ahead = min(1.0, max(0.0, done / int(count[2]))), 1 / int(count[2])
        here = self._place(self.step, self.inside)
        # Some jobs go back a step. The bar never does.
        self.part = max(self.part, here)
        until = max(self.part, self._place(self.step, min(1.0, self.inside + self.ahead)))
        whole = sum(self.takes)
        return {"steps": [{"name": n, "share": round(t / whole, 4)} for n, t in zip(self.names, self.takes)], "step": self.step,
                "part": round(self.part, 4), "until": round(until, 4), "takes": round((until - self.part) * whole, 1),
                "left": round((1 - self.part) * whole) if self.known else None, "fetching": self.fetching}

    def ends(self, fine):
        """Remember how long each step took, if the job was finished."""
        self._tick()
        if not fine or sum(self.spent) < 3:
            return
        try:
            paces = json.loads(self.file.read_text(encoding="utf-8"))
            if not isinstance(paces, dict):
                paces = {}
        except (OSError, ValueError):
            paces = {}
        now = [s / self.size for s in self.spent]
        # The last time counts for half, so that a faster PC or another model shows soon.
        paces[self.tool] = [round(n / 2 + old / self.size / 2, 1) if self.known else round(n, 1) for n, old in zip(now, self.takes)]
        try:
            self.file.write_text(json.dumps(paces), encoding="utf-8")
        except OSError:
            pass  # Then it guesses again next time.
