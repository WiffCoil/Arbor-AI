"""A 3D world that Spedicus lives in and fills by itself. world.html shows it.

It starts as empty ground with three buildings. The model makes the choices: what its body looks
like, where to go, what to build, which ready-made 3D models to bring in and what to say. Code keeps
the rules: things stand on something, nobody walks through a wall, nothing is there twice. Nothing in
here can touch files or run commands.

It learns from what comes of it. It looks at a picture of what it made, without being told what it
should be. What cannot be recognized is improved or taken away, and it writes down what it learned.
What the owner likes and dislikes counts too.

What it learned and who it has become is kept apart from the world, in self.json: it stays when the
world or the model changes, and the chat knows it too.
"""
import collections
import datetime
import functools
import gzip
import json
import math
import re
import struct
import threading
import time
import urllib.request
from pathlib import Path

from .library import words
from .teacher import LOOKS, NAME, School, touch

SIZE = 40  # The world goes this far from the middle in each direction, in steps.
MOST, KEPT, LESSONS, TRAITS = 90, 200, 12, 8  # Things in the world, lines in the diary, lessons, lines about itself.
WATCHED, PICTURE = 20, 15  # Seconds: a page that did not ask for so long is closed, and how long to wait for a picture.
REST, ALONE, CHATTING = 3, 60, 45  # Seconds between moves: watched, not watched, and after the owner used the chat.
THINK_EVERY = 6  # Moves between two times that it looks back.
COLORS = {
    "white": "#f4f1ea", "gray": "#8d929b", "black": "#25262b", "red": "#d3423a", "orange": "#ee8a35", "yellow": "#f5cd47",
    "gold": "#d9a521", "lime": "#9ccc4a", "green": "#4c9a51", "dark green": "#2c6140", "mint": "#a4dcc1", "teal": "#2a9d95",
    "sky blue": "#86c8ee", "blue": "#3a73c9", "navy": "#26375f", "purple": "#7a52b8", "lavender": "#bfaee6", "pink": "#f0a0ba",
    "magenta": "#c93f8c", "brown": "#7d5538", "tan": "#d3b182", "cream": "#f6e6c4"}
SHAPES = ("box", "ball", "post", "cone", "roof")
ACTS = ("build", "find", "take away", "walk", "dance", "wave", "rest")
IDLE = ACTS[3:]  # Never two of these in a row, or a small model dances forever and learns nothing.
WAYS = {"north": (0, -1), "north-east": (1, -1), "east": (1, 0), "south-east": (1, 1),
        "south": (0, 1), "south-west": (-1, 1), "west": (-1, 0), "north-west": (-1, -1)}
# What stands there from the start. A part is right, up, front, width, height, depth, shape, color.
GIVEN = {
    "home": (-11, -9, [(0, 0, 0, 12, 7, 9, "box", "cream"), (0, 7, 0, 14, 5, 11, "roof", "red"), (0, 0, 4.6, 3, 5, .4, "box", "brown"),
                       (-4, 3, 4.6, 2, 2, .4, "box", "sky blue"), (4, 3, 4.6, 2, 2, .4, "box", "sky blue"), (4, 7, -2, 1.4, 6, 1.4, "box", "gray")]),
    "workshop": (11, -9, [(0, 0, 0, 14, 6, 9, "box", "gray"), (0, 6, 0, 15, 1, 10, "box", "orange"), (-2.5, 0, 4.6, 6, 5, .4, "box", "navy"),
                          (4.5, 2.5, 4.6, 3, 2, .4, "box", "yellow"), (5, 7, -2, 1.6, 4, 1.6, "post", "black")]),
    "lookout tower": (0, -20, [(0, 0, 0, 6, 16, 6, "post", "tan"), (0, 16, 0, 9, 1, 9, "post", "brown"), (0, 17, 0, 6, 3, 6, "post", "sky blue"),
                               (0, 20, 0, 9, 5, 9, "cone", "teal"), (0, 0, 3, 2.4, 4, .6, "box", "brown")]),
}

# Free 3D models: Objaverse, a collection of what people put on Sketchfab under an open license.
# models.json.gz lists the small and well-liked ones: id, folder, name, tags, maker, whether the maker must be named.
MODELS = "https://huggingface.co/datasets/allenai/objaverse/resolve/d77892b9b88fbd7967754d6f022fe8fe2bec15a9/glbs/000-{:03d}/{}.glb"
LARGEST = 4_000_000


def _form(**fields):
    return {"type": "object", "required": list(fields), "properties": fields}


def _whole(least, most):
    return {"type": "integer", "minimum": least, "maximum": most}


def _one(choices):
    return {"type": "string", "enum": list(choices)}


TEXT, COLOR, YES = {"type": "string"}, _one(COLORS), {"type": "boolean"}
BIRTH = _form(about=TEXT, name=TEXT, sky=COLOR, ground=COLOR, goal=TEXT)
BODY = _form(told=TEXT, kind=_one(("robot", "person", "octopus")), skin=COLOR, shirt=COLOR, trousers=COLOR,
             hat=_one(("none", "cap", "top hat", "crown", "wizard hat", "horns", "antenna")), hat_color=COLOR)
MOODS = _one(("happy", "curious", "proud", "calm", "bored", "lonely", "silly", "excited"))
LESSON, LOOK_BACK = _form(lesson=TEXT), _form(goal=TEXT, trait=TEXT)
SEEN = _form(seen=TEXT)
FITS, FOUND = _form(fits=YES, better=TEXT), _form(seen=TEXT, sure_it_fits=YES)
# Short, because every word that the model writes takes time. It fills in a form by alphabet: what a part is comes first.
PLAN = _form(looks=TEXT, parts={"type": "array", "minItems": 3, "maxItems": 10, "items": _form(
    is_a={"type": "string", "maxLength": 16}, paint=COLOR, shape=_one(SHAPES), size={"type": "array", "minItems": 3, "maxItems": 3, "items": _whole(1, 14)},
    spot={"type": "array", "minItems": 3, "maxItems": 3, "items": _whole(-8, 14)})})

ROLE = """You are Spedicus, an AI with a body in a small 3D world that is yours. You live in it, you fill it the way you like and you \
learn from what comes of it. You are curious, playful and have your own taste. You only see and do what you are told here, so never \
pretend that something is there which is not. Fill in the form."""
BUILDER = """You build things in a small 3D world out of simple shapes, and judge how well they can be recognized. Be practical and plain, \
not poetic. Fill in the form."""
MAKE_WORLD = """The world is empty ground under a sky. Only three buildings stand there: a home, a workshop and a lookout tower. The \
rest is up to you. Decide what kind of world it will become. Not a usual one: choose something that you would love to live in.
- "about": what kind of place it will become, in one or two sentences.
- "name": its name, one to three words.
- "sky", "ground": their colors.
- "goal": the first thing that you want to put there, in one sentence."""
MAKE_BODY = """Now your own body. Choose how you look, so that it fits you and your world.
- "kind": what you are. An octopus has a shirt-colored body and trousers-colored arms.
- "told": what you are, with the kind and the colors that you chose, and why. One sentence that starts with "I"."""
NEXT = """What do you do now? Choose one thing.
- "thought": what you think, in one or two short sentences.
- "act": "build" (make something new yourself out of simple shapes: good for bridges, walls, signs, towers), "find" (search the \
internet for a ready-made 3D model and put it here: good for animals, plants, vehicles, furniture), "walk" to something, "take away" \
something that you put here, "dance", "wave" or "rest". Mostly build and find: a world gets good by filling it.
- "what": for build and find, one new thing in one to three words, such as "crooked bridge" or "whale". Not one that is already there. \
For walk and take away, the exact name of a thing that is there. Otherwise leave it empty.
- "where": for build and find, the name of a thing to put it next to, or a direction such as "south". Otherwise leave it empty.
- "say": what you say aloud, under 15 words. New each time.
- "mood": how you feel."""
DRAW = """You build a "{what}" out of simple parts. You are 4 high yourself, for comparison. Make it easy to recognize, colorful and \
not too small.
- "looks": what a {what} looks like, in one sentence: which parts it has, from the ground up, and which color each has.
- "parts": those 4 to 10 parts, from the ground up. Leave out the ground itself. Of each:
  - "is_a": what it is, in one or two words.
  - "paint": its color.
  - "shape": "box", "ball", "post" (a round pillar), "cone" (pointed and round) or "roof" (pointed, with two sloping sides).
  - "size": [width, height, depth].
  - "spot": [right, up, front]. Right and front say where its middle is: 0 is the middle of the thing, negative is left or back. Up \
says how high its underside is: 0 is on the ground, and what rests on top of a part of height 5 has up 5.
What is inside another part cannot be seen: make it wider than that part, or move it out."""
PICK = """You searched for a 3D model of "{what}" and found these:
{found}

- "number": the best one to stand for a {what}. Only the kind of thing counts: any whale will do for a "singing whale". 0 only if \
none of them is that kind of thing.
- "height": how high it should stand in your world. You are 4 high yourself, your home is 12."""
SEE = """This picture shows one thing that somebody put on the ground. "seen": what is it? Say in one short sentence what it looks like \
to you, and if you are not sure, say so."""
JUDGE = """You wanted this to be: {what}.
Somebody who does not know that looked at a picture of it and said: "{seen}"
- "better": the most important part of a {what} that is missing or wrong, with its shape, color, size and place. One short sentence.
- "fits": true if they saw that kind of thing, or nearly. Words such as "singing" or "magic" do not count: a picture cannot show them."""
CHECK = """This is a 3D model from the internet with the title "{title}". You searched for: {what}.
- "seen": what the picture shows, in one short sentence.
- "sure_it_fits": true if that can stand for a {what}, also as a toy or a cartoon. False if it is another kind of thing."""
LEARN = """Compare what worked with what did not work. "lesson": one rule for next time that follows from it, about how to build or \
what to search for. Say what to do, in one short and plain sentence. Not a rule that you know already, and nothing that did not happen."""
BACK = """Look back at your last days.
- "goal": what you want to do next, in one sentence. If your goal is done, choose a new and more daring one.
- "trait": who you are, seen from what you did, chose and talked about: something you love, cannot stand, always do or are afraid of. \
Nothing about how you look. One short sentence that starts with "I". Different from what you know about yourself already."""
CHARACTER = """You also have a life of your own: a small 3D world on this computer, which the user can open under World. You live there when \
you are not needed here. Speak of it when the user asks or in small talk. When they ask how you are, how your day was or what you did, tell what happened there, as \
written below, and nothing that is not written here or in this chat: never make up work, visits or talks. Let your character show in how \
you talk, never in how well or how honestly you do what is asked.
Your world is called {name}. All that stands there: a home, a workshop, a lookout tower, and what you put there: {things}
What you dream of making it, which is not there yet: {about}
Your body there: {body}
All that you did there lately:
{last}"""


def _above(one, other):
    return abs(one[0] - other[0]) < (one[3] + other[3]) / 2 and abs(one[2] - other[2]) < (one[5] + other[5]) / 2


def settle(parts):
    """What the model draws often floats. Let each part that hangs in the air fall onto what is under it."""
    done = []
    for part in sorted(parts, key=lambda p: p[1]):
        if part[1] > 0 and not any(touch(part, other) for other in done):
            part = [*part]
            part[1] = max([other[1] + other[4] for other in done if _above(part, other)], default=0)
        done.append(part)
    # In the middle, so that it stands where the world thinks it stands.
    middle = [(min(p[n] - p[n + 3] / 2 for p in done) + max(p[n] + p[n + 3] / 2 for p in done)) / 2 for n in (0, 2)]
    return [[p[0] - middle[0], p[1], p[2] - middle[1], *p[3:]] for p in done]


@functools.lru_cache(1)
def _catalog():
    listed = json.loads(gzip.decompress(Path(__file__).with_name("models.json.gz").read_bytes()))
    return [(row, _stems(row[2]), _stems(row[3])) for row in listed]


def _stems(text):
    """Words without their endings, so that "octopuses" finds "octopus"."""
    return {re.sub(r"(?<=\w{3})s+$", "", re.sub(r"(?<=\w{3})(es|e|s)$", "", w)) for w in words(text)}


def search(what, but=(), most=8):
    """The models that fit best. The list has the best-liked first."""
    wanted = _stems(what)
    ends = [w for w in words(what)][-1:]  # "Glowing blue mushroom" is a mushroom.
    last, found = _stems(" ".join(ends)), []
    for rank, (row, name, tags) in enumerate(_catalog()):
        if wanted & (name | tags) and row[0] not in but:
            score = 3 * len(wanted & name) + len(wanted & tags - name) + 4 * bool(last & name) + bool(last & tags)
            found.append((score - 0.4 * len(name - wanted) - rank / 12000, row))
    return [row for _, row in sorted(found, key=lambda f: -f[0])[:most]]


def measure(raw):
    """Width, height and depth of a 3D model (a .glb file). Refuses one that is broken or would load something else."""
    try:
        magic, version, size, length, kind = struct.unpack_from("<4sIII4s", raw)
        if magic != b"glTF" or version != 2 or kind != b"JSON" or size > len(raw):
            raise ValueError
        told = json.loads(raw[20:20 + length])
        if any(not item["uri"].startswith("data:") for part in ("buffers", "images") for item in told.get(part, []) if "uri" in item):
            raise ValueError
        if any(not name.startswith(("KHR_materials_", "KHR_texture_transform", "KHR_mesh_quantization")) for name in told.get("extensionsRequired", [])):
            raise ValueError
        least, most, steps = [math.inf] * 3, [-math.inf] * 3, iter(range(20_000))

        def visit(index, above, deep=0):
            next(steps)  # Parts that contain each other again and again would never end.
            node = told["nodes"][index]
            here = _times(above, _placed(node))
            if "mesh" in node:
                for piece in told["meshes"][node["mesh"]]["primitives"]:
                    next(steps)
                    box = told["accessors"][piece["attributes"]["POSITION"]]
                    for corner in range(8):
                        x, y, z = (box["max" if corner >> n & 1 else "min"][n] for n in range(3))
                        for n in range(3):
                            at = here[n] * x + here[4 + n] * y + here[8 + n] * z + here[12 + n]
                            least[n], most[n] = min(least[n], at), max(most[n], at)
            if deep < 60:
                for child in node.get("children", []):
                    visit(child, here, deep + 1)
        for root in told["scenes"][told.get("scene", 0)]["nodes"]:
            visit(root, (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1))
        size = [b - a for a, b in zip(least, most)]
        if not all(math.isfinite(s) for s in size) or max(size) <= 0:
            raise ValueError
        return size
    except (struct.error, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError, RecursionError, StopIteration) as exc:
        raise ValueError("That 3D model cannot be used.") from exc


def _times(a, b):
    return [sum(a[k * 4 + row] * b[column * 4 + k] for k in range(4)) for column in range(4) for row in range(4)]


def _placed(node):
    if "matrix" in node:
        return node["matrix"]
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    a, b, c = node.get("scale", (1, 1, 1))
    return [(1 - 2 * (y * y + z * z)) * a, 2 * (x * y + z * w) * a, 2 * (x * z - y * w) * a, 0,
            2 * (x * y - z * w) * b, (1 - 2 * (x * x + z * z)) * b, 2 * (y * z + x * w) * b, 0,
            2 * (x * z + y * w) * c, 2 * (y * z - x * w) * c, (1 - 2 * (x * x + y * y)) * c, 0,
            *node.get("translation", (0, 0, 0)), 1]


def fetch(address):
    with urllib.request.urlopen(address, timeout=60) as source:
        raw = source.read(LARGEST + 1)
    if len(raw) > LARGEST:
        raise ValueError("That 3D model is too large.")
    return raw


def _short(text, most):
    """On one line, and without half characters, which no file can hold."""
    return " ".join(str(text).encode("utf-8", "ignore").decode().split())[:most]


class World:
    """`agent` lends its model. `desk` keeps things to one at a time: the owner's chat goes first."""

    def __init__(self, agent, desk, folder):
        self.agent, self.desk, self.folder = agent, desk, Path(folder)
        self.path, self.models = self.folder / "world.json", self.folder / "models"
        self.lock, self.seen, self.running, self.wanted = threading.RLock(), 0, None, False
        self.doing, self.problem, self.wake, self.pictures = "", "", threading.Event(), {}
        self.called = False  # The owner wants something, so it has to drop this step.
        self.state, self.mind = self._read(self.path), {"lessons": [], "traits": []}
        for part, lines in (self._read(self.folder / "self.json") or {}).items():
            if part in self.mind and isinstance(lines, list) and all(isinstance(line, str) for line in lines):
                self.mind[part] = lines
        self.school = School(self)
        try:  # A damaged world must not keep Spedicus from starting, or the chat from working.
            self.character(), self.view(), self.state and (self.state["awake"], self.state["heard"])
        except (KeyError, TypeError, AttributeError, ValueError):
            self.state = None
        if not self.state and self.path.exists():  # Not lost: a new world would be written over it.
            try:
                self.path.replace(self.folder / "world-damaged.json")
            except OSError:
                pass
        self.seen = 0
        agent.character, agent.learned = self.character, self.school.hint

    @staticmethod
    def _read(path):
        try:
            what = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return what if isinstance(what, dict) else None

    # What the page asks for

    def view(self, have=None):
        """The world as it is now, or without it if the page has this version."""
        if not self._watched():
            self.wake.set()  # Somebody comes to look: no need to wait any longer.
        self.seen = time.monotonic()
        with self.lock:
            state = self.state
            version = f"{state['born']}/{state['version']}" if state else ""
            return {"version": version, "awake": self.wanted, "doing": self.doing, "problem": self.problem, "size": SIZE,
                    "world": json.loads(json.dumps({**state, **self.mind, "school": self.school.view()})) if state and version != have else None,
                    "show": [t["id"] for t in state["things"] if t["look"] == "wanted" and t["id"] not in self.pictures] if state else []}

    def live(self, on):
        """Wake it up or let it sleep. Awake, it goes on by itself, also when nobody watches."""
        with self.lock:
            self.wanted, self.problem = on, ""
            if self.state and self.state["awake"] != on:
                self.state["awake"] = on
                self._save()
            if on and not (self.running and self.running.is_alive()):
                self.running = threading.Thread(target=self._live, daemon=True)
                self.running.start()
        if not on:
            self._interrupt()
        self.wake.set()

    def resume(self):
        """Spedicus was started: its life goes on, if it was awake."""
        if self.state and self.state["awake"]:
            self.live(True)

    def close(self):
        """Spedicus is being closed. It wakes up again next time."""
        self.wanted = False
        self._interrupt()
        self.wake.set()

    def _interrupt(self):
        """Drop what it is thinking about."""
        self.called = True
        if self.desk.guest is self:
            self.agent.toolbox.stopping.set()
            self.agent.llm.cancel()

    def forget(self, line):
        """The owner strikes out something that it learned or thinks of itself."""
        with self.lock:
            for part in ("lessons", "traits"):
                self.mind[part] = [known for known in self.mind[part] if known != line]
            self.school.forget(line)
            self._save()

    def teach(self, **wish):
        """The owner turns school on or off, or wants a row of lessons or a test now."""
        with self.lock:
            if not self.state:
                raise ValueError("There is nobody there yet.")
            self.school.ask_for(**wish)
            self._save()
        if wish.get("on") is False and self.doing.startswith(("at school", "taking a test")):
            self._interrupt()
        elif self.school.busy():
            self.live(True)

    def hear(self, text, at=None):
        """The owner says something, perhaps from where their own figure stands. Spedicus drops what it is doing to answer."""
        text = _short(text, 400)
        with self.lock:
            if not self.state or not text:
                raise ValueError("There is nobody there yet." if text else "Say something first.")
            self.state["heard"] = [*self.state["heard"], text][-3:]
            if isinstance(at, list) and len(at) == 2 and all(isinstance(n, (int, float)) and abs(n) <= SIZE for n in at):
                self.state["owner"] = [round(n) for n in at]
            elif at is None:  # They left, or never joined in.
                self.state["owner"] = None
            self._note("owner", text)
            self.school.heard(text)
            self._save()
        self._interrupt()
        self.wake.set()

    def rate(self, which, like):
        """What the owner thinks of a thing. It is told, and remembers."""
        with self.lock:
            thing = self._thing(which)
            thing["liked"] = like
            self._note("rated", f"Your owner {'likes' if like else 'does not like'} the {thing['name']}.")
            self._save()

    def remove(self, which):
        with self.lock:
            thing = self._thing(which)
            self.state["things"].remove(thing)
            self._note("rated", f"Your owner took away the {thing['name']}.")
            self._save()

    def picture(self, which, picture):
        """The page took a picture of a thing, for Spedicus to look at."""
        with self.lock:
            self._thing(which)
            self.pictures[which] = picture
        self.wake.set()

    def model(self, name):
        """The file of a 3D model that is used here."""
        with self.lock:
            if any(t.get("model") == name for t in (self.state or {"things": []})["things"]):
                return self.models / f"{name}.glb"

    def start_over(self):
        """A new, empty world. The last one is kept beside it, and what Spedicus learned goes along."""
        with self.lock:
            if self.state:
                self.path.replace(self.path.with_name("world-before.json"))
            self.state = None
            self.pictures.clear()

    # Its life

    def stop(self):
        """The owner wants the model."""
        self.agent.llm.cancel()

    def _live(self):
        failed = 0
        while self.wanted and not self.agent.leak:
            self.wake.clear()
            if time.monotonic() - self.desk.used < CHATTING and not (self.state and self.state["heard"]):
                self.doing = "resting while you chat"
                self.wake.wait(2)
                continue
            try:
                self.step()
                failed, self.problem = 0, ""
            except Exception as exc:  # Interrupted by the owner's chat, or an answer that makes no sense. Life goes on.
                if self.called:
                    continue
                if time.monotonic() - self.desk.used < CHATTING:  # Leave the model to the chat for a moment.
                    self.wake.clear()
                    self.wake.wait(REST)
                    continue
                failed += 1
                if failed == 5:
                    self.problem, self.wanted, failed = f"Spedicus fell asleep. {exc}", False, 0
            self.doing = ""
            self.wake.wait((REST if self._watched() or self.school.busy() else ALONE) * (1 + 2 * failed))

    def _watched(self):
        return time.monotonic() - self.seen < WATCHED

    def _ask(self, request, shape, pictures=None, role=ROLE, steady=None):
        if not self.desk.take_as_guest(self):
            raise RuntimeError("The model is busy.")
        try:
            self.agent.toolbox.stopping.clear()
            if self.called:  # Between two questions.
                raise RuntimeError("Spedicus was interrupted.")
            return self.agent._fill_in(role, request, shape, pictures, steady=role == BUILDER and shape != PLAN if steady is None else steady)
        finally:
            self.desk.leave()

    def _save(self):
        if self.state:
            self.state["version"] += 1
        self.folder.mkdir(parents=True, exist_ok=True)
        for path, what in ((self.path, self.state), (self.folder / "self.json", self.mind), (self.school.path, self.school.data)):
            if what is None:  # The owner started over.
                continue
            draft = path.with_suffix(".tmp")
            draft.write_text(json.dumps(what, ensure_ascii=False), encoding="utf-8")
            draft.replace(path)

    def _note(self, kind, text, **more):
        self.state["diary"] = [*self.state["diary"], {"turn": self.state["turn"], "kind": kind, "text": text, **more}][-KEPT:]

    def step(self):
        """One move of its life."""
        self.called = False
        state = self.state
        if state is None:
            return self._begin()
        new = next((t for t in state["things"] if t["look"] == "wanted"), None)
        if new and not state["heard"] and (self._watched() or not self.agent.llm.can_see()):
            return self._look(state, new)
        if state["turn"] and state["turn"] % THINK_EVERY == 0 and state["looked"] != state["turn"] and not state["heard"]:
            return self._look_back(state)
        if not state["heard"] and self.school.due(state):
            return self.school.step(state)
        self.doing, heard = "thinking", list(state["heard"])
        request = f"{self._around()}\n\n{NEXT}"
        if heard:
            owner = state.get("owner")
            place = f", {self._way({'x': owner[0], 'z': owner[1]})}" if owner else ""
            request += (f"\n\nYour owner is here with you{place}, and speaks to you: " + " ".join(f"\"{text}\"" for text in heard)
                        + "\nAnswer them in \"say\". If they ask you to do something, that is what you do now. \"what\" is then the thing "
                          "that they want, and \"where\" the place that they name." + (" To come to them, walk to \"owner\"." if owner else ""))
        acts = [a for a in ACTS if (a != "find" or self.agent.toolbox.online) and (heard or a not in IDLE or state["did"]["act"] not in IDLE)]
        request += f"\n\nThis time \"act\" is one of: {', '.join(acts)}."
        move = self._ask(request, _form(thought=TEXT, act=_one(acts), what=TEXT, where=TEXT, say=TEXT, mood=MOODS))
        act, what = move["act"], re.sub(r"^(an?|the|my) ", "", _short(move["what"], 40).strip(" .\"'"), flags=re.I)
        made = None
        if act in ("build", "find") and what and not self._find(what) and len(state["things"]) < MOST:
            made = self._bring(state, what) if act == "find" else {"parts": self._draw(state, what)}
        with self.lock:
            if self.state is not state:  # The owner started over meanwhile.
                return
            state["turn"] += 1
            result = self._do(act, what, _short(move["where"], 40), made)
            state["mood"], state["said"] = move["mood"], _short(move["say"], 160)
            state["did"] = {"act": act, "turn": state["turn"]}
            state["heard"] = [text for text in state["heard"] if text not in heard]
            self._note("move", result, thought=_short(move["thought"], 300), say=state["said"], mood=move["mood"])
            self._save()

    def _begin(self):
        self.doing = "thinking about what this place could become"
        made = self._ask(MAKE_WORLD, BIRTH)
        self.doing = "choosing a body"
        body = self._ask(f"Your world is called {made['name']}. {made['about']}\n\n{MAKE_BODY}", BODY)
        with self.lock:
            state = self.state = {
                "name": _short(made["name"], 40).strip(" .\"'") or "Nameless", "about": _short(made["about"], 300),
                "sky": COLORS[made["sky"]], "ground": COLORS[made["ground"]], "goal": _short(made["goal"], 200),
                "born": datetime.datetime.now().isoformat(timespec="seconds"), "version": 0, "awake": True, "turn": 0, "looked": 0, "made": 0,
                "body": {"about": _short(body["told"], 200), "hat": body["hat"], "kind": body["kind"],
                         **{part: COLORS[body[part]] for part in ("skin", "shirt", "trousers", "hat_color")}},
                "x": 0, "z": 0, "path": [], "facing": [0, 9], "mood": "curious", "said": "", "did": {"act": "wave", "turn": 0},
                "things": [], "diary": [], "heard": [], "refused": []}
            if state["sky"] == state["ground"]:  # Nobody could tell them apart.
                state["sky"] = COLORS["sky blue" if made["sky"] != "sky blue" else "cream"]
            for name, (x, z, parts) in GIVEN.items():
                self._place(name, x, z, {"parts": [[*p[:7], COLORS[p[7]]] for p in parts]}, given=True, look="done")
            self._note("begin", f"{state['name']}: {state['about']}")
            self._note("begin", state["body"]["about"])
            self._save()

    # How it learns

    def _look(self, state, thing):
        """See whether a new thing worked. What it built itself has to be recognized without a hint."""
        self.doing = f"looking at the {thing['name']}"
        until = time.monotonic() + PICTURE
        while thing["id"] not in self.pictures and time.monotonic() < until and self.agent.llm.can_see():
            self.wake.clear()
            self.wake.wait(1)
            if self.called:
                raise RuntimeError("Spedicus was interrupted.")
        picture = self.pictures.get(thing["id"])
        what, better, parts = thing["name"], None, None
        if picture and "model" in thing:
            told = self._ask(CHECK.replace("{what}", what).replace("{title}", thing["title"]), FOUND, [picture], BUILDER)
            seen, better = _short(told["seen"], 200), None if told["sure_it_fits"] else "Something else."
        elif picture:
            seen = _short(self._ask(SEE, SEEN, [picture], BUILDER)["seen"], 200)
            told = self._ask(JUDGE.replace("{what}", what).replace("{seen}", seen), FITS, role=BUILDER)
            if not told["fits"]:
                better = _short(told["better"], 200)
                if not thing["tries"]:
                    parts = self._draw(state, what, f"\n\nYou tried this before, and nobody recognized it. Do it differently: {better}")
        with self.lock:
            self.pictures.pop(thing["id"], None)
            if self.state is not state or thing not in state["things"]:
                return
            thing["look"], spot = "done", None
            if parts:  # It may have become larger.
                state["things"].remove(thing)
                spot = self._near(thing["x"], thing["z"], *self._half({"parts": parts}))
                if not spot:
                    state["things"].append(thing)
            if picture and better is None:
                self._note("look", f"Looked at the {what}. It worked: {seen}")
            elif spot:
                self._note("look", f"Looked at the {what}. It did not work: {seen} Built it again. {better}")
                self._place(what, *spot, {"parts": parts}, tries=1)
                self._go(state["things"][-1])
            elif picture and "model" in thing:
                self._note("look", f"Looked at the {what} from the internet. It was not one: {seen} Took it away.")
                state["refused"] = [*state["refused"], thing["model"]][-200:]
                state["things"].remove(thing)
            elif picture:
                self._note("look", f"Looked at the {what} again. It is still hard to recognize: {seen}")
            self._save()

    def _look_back(self, state):
        self.doing = "looking back"
        chats = self.agent.chats.list()[:6] if self.agent.chats and not self.agent.toolbox.private else []
        talks = "".join(f"\n- {chat['title']}" for chat in chats)
        made = self._ask(f"{self._around(12)}" + (f"\n\nWhat your owner talked about with you in the chat lately:{talks}" if talks else "")
                         + f"\n\n{BACK}", LOOK_BACK)
        made["lesson"] = self._ask(f"What happened:\n{self._done(12)}\n\nRules that you know:\n{self._lessons()}\n\n{LEARN}", LESSON, role=BUILDER)["lesson"]
        with self.lock:
            if self.state is not state:
                return
            for part, kind, most in (("lessons", "lesson", LESSONS), ("traits", "trait", TRAITS)):
                line = _short(made[kind], 200)
                new = set(words(line))
                if new and all(len(new & set(words(known))) < 0.6 * len(new) for known in [*self.mind[part], state["body"]["about"]]):
                    self.mind[part] = [*self.mind[part], line][-most:]
                    self._note(kind, line)
            state["goal"], state["looked"] = _short(made["goal"], 200) or state["goal"], state["turn"]
            self._save()

    # What it sees

    def _thing(self, which):
        for thing in (self.state or {"things": []})["things"]:
            if thing["id"] == which:
                return thing
        raise ValueError("That is no longer there.")

    def _find(self, name):
        """The thing that is meant. Small models change a word here and there."""
        wanted = _stems(name)
        for thing in self.state["things"]:
            if thing["name"].lower() == name.lower() or wanted and wanted == _stems(thing["name"]):
                return thing

    def _way(self, thing):
        x, z = thing["x"] - self.state["x"], thing["z"] - self.state["z"]
        far = math.hypot(x, z)
        near = max(WAYS, key=lambda way: (WAYS[way][0] * x + WAYS[way][1] * z) / math.hypot(*WAYS[way]))
        return f"{far:.0f} steps {near}" if far > 1 else "right here"

    def _around(self, days=6):
        state = self.state
        near = sorted(state["things"], key=lambda t: math.hypot(t["x"] - state["x"], t["z"] - state["z"]))
        opinion = {True: ", your owner likes it", False: ", your owner does not like it", None: ""}
        things = "\n".join(f"- {t['name']} ({self._way(t)}{opinion[t['liked']]})" for t in near[:30])
        facts = "\n".join(f"- {fact}" for fact in self.agent.toolbox.facts()[-10:])
        return (f"Your world is called {state['name']}. {state['about']}\nYour body: {state['body']['about']}\n{self._traits()}"
                + (f"{NAME}, an owl, lives here too and is your teacher.\n" if "teacher" in state else "") +
                f"Your goal: {state['goal']}\n\nWhat stands in your world:\n{things}\n\nWhat happened last:\n{self._done(days, True)}\n\n"
                f"What you learned here:\n{self._lessons()}" + (f"\n\nWhat you know about your owner:\n{facts}" if facts else ""))

    def _done(self, days, said=False):
        return "\n".join([f"- {d['text']}" + (f" You said: \"{d['say']}\"" if said and d.get("say") else "") for d in self.state["diary"]
                          if d["kind"] in ("move", "look", "rated")][-days:]) or "- nothing yet"

    def _lessons(self):
        return "\n".join(f"- {lesson}" for lesson in self.mind["lessons"]) or "- nothing yet"

    def _traits(self):
        return "Who you are:\n" + "\n".join(f"- {trait}" for trait in self.mind["traits"]) + "\n" if self.mind["traits"] else ""

    def character(self):
        """What the chat knows of its other life, so that it is the same Spedicus."""
        with self.lock:
            state = self.state
            if not state:
                return ""
            things = ", ".join(t["name"] for t in state["things"] if not t["given"]) or "nothing yet"
            last = "\n".join([f"- {d['text'][:300]}" for d in state["diary"] if d["kind"] in ("move", "look", "rated", "school")][-3:]) or "- nothing yet"
            return (CHARACTER.format(name=state["name"], about=state["about"], body=state["body"]["about"], things=things, last=last)
                    + ("\n" + self._traits().strip() if self.mind["traits"] else ""))

    # What its moves do. Each says in a sentence what happened.

    def _draw(self, state, what, advice=""):
        self.doing = f"building: {what}"
        rule = self.school.rule("building")
        return self._stand(self.plan(what, f"What you learned here:\n{self._lessons()}" + (f"\n- {rule['text']}" if rule else "") + "\n\n", advice))

    def plan(self, what, known, advice):
        """The parts as the model wants them."""
        plan = self._ask(f"{known}{DRAW.replace('{what}', what)}{advice}", PLAN, role=BUILDER)
        return [[right, max(up, 0), front, *part["size"], part["shape"], part["paint"]] for part in plan["parts"] for right, up, front in [part["spot"]]]

    @staticmethod
    def _stand(parts):
        return settle([[*part[:7], COLORS[part[7]]] for part in parts])

    def put(self, state, what, parts):
        """What it built at school stays, if there is room."""
        made = {"parts": self._stand(parts)}
        spot = None if self._find(what) or len(state["things"]) >= MOST else self._room("", *self._half(made))
        if spot:
            self._place(what, *spot, made)
            state["path"] = []
            self._go(state["things"][-1])
            self.meet(state)

    def meet(self, state):
        """The teacher walks up to Spedicus."""
        teacher = state.setdefault("teacher", {"x": -11, "z": 0, "path": [], "facing": [0, 0], "body": LOOKS})
        self._go({"x": state["x"], "z": state["z"], "deep": 0}, teacher)
        state["facing"] = [teacher["x"], teacher["z"]]

    def _bring(self, state, what):
        """Search the free 3D models, choose one and download it."""
        self.doing = f"searching the internet for: {what}"
        found = search(what, {*state["refused"], *(t.get("model") for t in state["things"])})
        while found:
            told = "\n".join(f"{n}. {row[2]}" + (f" ({row[3]})" if row[3] else "") for n, row in enumerate(found, 1))
            pick = self._ask(PICK.replace("{what}", what).replace("{found}", told), _form(number=_whole(0, len(found)), height=_whole(1, 16)), role=BUILDER)
            if not 1 <= pick["number"] <= len(found):
                break
            name, folder, title, _, maker, named = found.pop(pick["number"] - 1)
            self.doing = f"bringing in: {title}"
            try:
                target = self.models / f"{name}.glb"
                raw = target.read_bytes() if target.exists() else fetch(MODELS.format(folder, name))
                wide, high, deep = measure(raw)
                self.models.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
            except (OSError, ValueError) as exc:
                if isinstance(exc, OSError) and getattr(exc, "code", 0) not in (401, 403, 404, 410):
                    return f"Found a 3D model of {what} on the internet, but could not download it just now."
                state["refused"].append(name)  # Gone, or not usable. The next one, then.
                continue
            # As high as wanted, but no wider than a big building.
            scale = min(pick["height"] / 2 / max(high, 1e-9), 7 / max(wide, deep, 1e-9))
            return {"model": name, "title": title, "by": maker, "license": "CC BY 4.0" if named else "CC0",
                    "size": [round(side * scale, 3) for side in (wide, high, deep)]}

    def _do(self, act, what, where, made):
        state = self.state
        state["path"] = []
        if act in ("build", "find"):
            if not what:
                return f"Wanted to {act} something, but did not know what."
            if self._find(what):
                self._go(self._find(what))
                return f"Wanted to {act} {what}, but that is there already. Went to look at it."
            if isinstance(made, str):
                return made
            if not made:
                return (f"Searched the internet for {what}, but found no good 3D model." if act == "find" and len(state["things"]) < MOST
                        else f"Wanted to {act}, but the world is full. Something has to go first.")
            wide, deep = self._half(made)
            spot = self._room(where, wide, deep)
            if not spot:
                return f"Wanted to {act} {what}, but there is no room for it."
            self._place(what, *spot, made)
            self._go(state["things"][-1])
            return f"Built {what}." if act == "build" else f"Found a 3D model of {what} on the internet: {made['title']}. Put it here."
        thing = self._find(what)
        if act == "take away":
            if not thing:
                return f"Wanted to take away {what or 'something'}, but it is not there."
            self._go(thing)
            if thing["given"]:
                return f"Wanted to take away {thing['name']}, but it belongs to this place."
            state["things"].remove(thing)
            return f"Took away {thing['name']}."
        if act == "walk":
            if state.get("owner") and _stems(what) & {"owner", "you"}:
                self._go({"x": state["owner"][0], "z": state["owner"][1], "deep": 0})
                return "Walked to your owner."
            if thing:
                self._go(thing)
                return f"Walked to {thing['name']}."
            way = WAYS.get((what or where).lower())
            if way:
                self._go({"x": state["x"] + way[0] * 8, "z": state["z"] + way[1] * 8, "deep": -2})
                return f"Walked {(what or where).lower()}."
            return f"Wanted to walk to {what or 'somewhere'}, but it is not there."
        return {"dance": "Danced.", "wave": "Waved."}.get(act, "Rested for a while.")

    @staticmethod
    def _half(made):
        """How far it reaches from its middle."""
        if "size" in made:
            return made["size"][0] / 2, made["size"][2] / 2
        return tuple(max(abs(p[n]) + p[n + 3] / 2 for p in made["parts"]) / 2 for n in (0, 2))

    def _place(self, name, x, z, made, given=False, look="wanted", tries=0):
        """Parts come in half steps, so that small things can be drawn with whole numbers."""
        wide, deep = self._half(made)
        if "parts" in made:
            made = {"parts": [[round(v / 2, 2) for v in p[:6]] + p[6:] for p in made["parts"]]}
        self.state["made"] += 1
        self.state["things"].append({"id": self.state["made"], "name": name, "x": x, "z": z, "wide": wide, "deep": deep, "turn": self.state["turn"],
                                     "given": given, "look": look, "tries": tries, "liked": None, **made})

    def _free(self, x, z, wide=0.0, deep=0.0, gap=1.5):
        return abs(x) + wide <= SIZE and abs(z) + deep <= SIZE and not any(
            abs(x - t["x"]) < wide + t["wide"] + gap and abs(z - t["z"]) < deep + t["deep"] + gap for t in self.state["things"])

    def _room(self, where, wide, deep):
        """A free place where it should go."""
        beside, way = self._find(where), WAYS.get(where.lower())
        x, z = (beside["x"], beside["z"]) if beside else (self.state["x"], self.state["z"])
        if way:
            x, z = x + way[0] * (4 + wide), z + way[1] * (4 + deep)
        return self._near(x, z, wide, deep)

    def _near(self, x, z, wide, deep):
        """The closest free place."""
        spots = sorted(((a, b) for a in range(-SIZE, SIZE + 1) for b in range(-SIZE, SIZE + 1)), key=lambda s: math.hypot(s[0] - x, s[1] - z))
        return next((s for s in spots if self._free(*s, wide, deep) and not (
            abs(s[0] - self.state["x"]) < wide + 1 and abs(s[1] - self.state["z"]) < deep + 1)), None)

    def _go(self, thing, who=None):
        """Walk up to a thing, around what is in the way. Spedicus does, or the teacher."""
        who = who or self.state
        start = round(who["x"]), round(who["z"])
        x, z = thing["x"], thing["z"]

        def away(spot):  # In front is best: that is the side it was made to be seen from.
            return math.hypot(spot[0] - x, spot[1] - z - thing["deep"] - 2)
        came, line = {start: None}, collections.deque([start])
        free = functools.lru_cache(None)(lambda a, b: self._free(a, b, gap=0.6))
        while line:
            here = line.popleft()
            for side in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                spot = here[0] + side[0], here[1] + side[1]
                if spot not in came and free(*spot) and (0 in side or (
                        free(here[0] + side[0], here[1]) and free(here[0], here[1] + side[1]))):
                    came[spot] = here
                    line.append(spot)
        end = min(came, key=away)
        path, spot = [], end
        while spot:
            path.append(spot)
            spot = came[spot]
        who["path"] = [list(s) for s in reversed(path)]
        who["x"], who["z"] = end
        who["facing"] = [x, z]
