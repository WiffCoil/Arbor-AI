"""Film school: how Spedicus makes an acted-out cartoon, step by step.

It is taught the way a person would teach it: one small task at a time, with a worked example, and a
check that says what is wrong in words it can use. The model invents and chooses. Code holds it to
the rules, and stage/play.js draws what it chose. Things it has to draw itself are looked at without
saying what they should be; only one that is recognized goes into the sketchbook, where it stays.
"""
import base64
import difflib
import json
import os
import random
import re
from pathlib import Path

from . import addons, shorts, sound
from .library import words
from .stories import SHAPES, VISITORS

ENDING = "Subscribe for more."
MADE_BY = "This video was made by AI."
TRIES, MOST_PARTS = 3, 16
PLACES = ["bedroom", "kitchen", "bathroom", "living room", "street", "car", "laundry room", "park", "school", "office", "shop", "space", "sea",
          "inside the body", "nowhere"]
PEOPLE = ["you", "mom", "dad", "grandma", "kid", "friend", "boss", "nobody"]
ACTS = ["stands", "walks", "runs", "jumps", "falls", "points", "holds", "eats", "throws", "hides", "sleeps", "shakes", "cheers", "cries",
        "thinks", "looks closely", "panics", "hugs", "is stuck"]
FEELINGS = ["happy", "scared", "angry", "sad", "surprised", "tired", "disgusted", "proud", "embarrassed", "calm"]
MOVES = ["sits", "falls", "flies in", "grows", "shrinks", "shakes", "spins", "floats away", "chases", "hits", "swallows", "melts", "hides", "multiplies",
         "explodes", "burns", "stinks", "splashes", "talks", "jumps", "runs", "breaks", "glows"]
CAMERAS = ["push in", "zoom in", "zoom out", "shake", "close on face", "close on thing"]
SIZES = ["small", "big", "giant"]
COLORS = {"white": "#ffffff", "light grey": "#dfe6f2", "grey": "#aab4c8", "dark grey": "#7d8aa5", "black": "#2b2840", "red": "#e8432e", "dark red": "#b52a18",
          "orange": "#ff9d3c", "yellow": "#ffd83b", "cream": "#ffe0b8", "tan": "#d9a066", "brown": "#a8653a", "dark brown": "#7a4a34", "pink": "#ff9fc0",
          "hot pink": "#e8558a", "light purple": "#c9a8ee", "purple": "#9a6fd0", "dark purple": "#5b3b8c", "light blue": "#bfeaff", "blue": "#4aa3ff",
          "dark blue": "#2f5fb8", "teal": "#18b3a6", "light green": "#b4ec7a", "green": "#62c455", "dark green": "#2f8f4e"}
SURFACES = ["furry", "feathered", "scaly", "spotted", "striped", "wooden", "checked", "shiny"]
KINDS = ["oval", "box", "triangle", "dome", "bowl", "drop", "star", "heart"]
# Words in a line that say where it happens, or when. Without one the story stays where it is.
HINTS = {"bedroom": "bed blanket bedroom mattress", "kitchen": "kitchen fridge freezer stove oven cereal counter", "bathroom": "bathroom shower toilet bathtub tub",
         "laundry room": "washing washer dryer laundry", "living room": "sofa couch tv television carpet hallway living", "car": "seatbelt dashboard steering wheel driver driver's backseat windshield drives driving", "street": "street outside road bus sidewalk traffic", "park": "park tree grass bench", "school": "school classroom teacher",
         "office": "office work desk meeting", "shop": "shop store supermarket mall", "space": "space moon rocket planet", "sea": "sea ocean beach boat island",
         "inside the body": "stomach belly brain lungs"}
# What a thing can put on. From then on it wears it in every picture.
WEARS = {"mustache": r"mo?ustache", "hat": r"hat\b", "glasses": r"glasses", "crown": r"crown", "tie": r"\b(bow ?)?tie\b", "scarf": r"scarf"}
NIGHT, DAY = r"\b(night|midnight|dark|asleep|a\.?m\.?)\b|in the morning", r"\b(sunrise|daylight|noon|lunch|next (day|morning)|breakfast)\b"
# Who speaks how: a voice, and how much higher or lower than usual.
VOICES = {"you": ("puck", 1.0), "mom": ("bella", 1.0), "dad": ("michael", 1.0), "grandma": ("emma", 0.95), "kid": ("sarah", 1.22),
          "friend": ("eric", 1.0), "boss": ("onyx", 1.0), "thing": ("lily", 1.25)}
# What is heard when something happens.
SOUNDS = {"falls": "thud", "flies in": "whoosh", "grows": "pop", "shrinks": "stop", "shakes": "shake", "spins": "spin", "floats away": "swim",
          "chases": "whoosh", "hits": "thud", "melts": "stop", "hides": "pop", "multiplies": "pop", "explodes": "boom", "burns": "whoosh",
          "stinks": "creak", "splashes": "swim", "jumps": "pop", "runs": "whoosh", "breaks": "snap", "glows": "ding"}
ACT_SOUNDS = {"falls": "thud", "runs": "whoosh", "jumps": "pop", "throws": "whoosh", "panics": "shake", "cheers": "ding", "hides": "creak"}

ROLE = "You make short funny cartoons that people watch to the end. You do each task by filling in a form."

STORY = """You write a short cartoon. A voice says the lines, and every line gets its own moving picture.
- Everything happens BECAUSE of the line before. No new creature, person or thing joins in without a reason.
- Every line is something that a camera can film: somebody does something, or something moves, breaks or grows. Never explain a feeling.
- The words name real things that can be seen: a door, a lamp, a sleeve, a spoon. What happens is silly, but anybody can picture it at once.
- 4 to 12 short spoken words. Tell it to "you", as if it happens right now.
- Cartoon things may do what people do: ring a doorbell, wear a hat, call your mom."""
# What a thing may want. Each is easy to understand, funny for a thing, and something that you can give it at the end.
WANTS = ["an apology", "a hug", "to sleep in your bed", "your dinner", "to go home", "to be your best friend", "a birthday party", "to wear your clothes",
         "to watch TV with you", "your job", "a holiday", "your phone", "to meet your mom", "a bath", "to drive your car", "to go to school"]
COMMON = set("""with from your you're into that this they them then there have has had over under back down what when will would could just like more very
you does doesn't don't didn't it's its the and but now out all off for are was were not one two gets get goes comes your you're""".split())

CAST = """These are the lines of a cartoon. Which things must be drawn for it? Things are objects, animals and monsters. People, body parts, \
rooms, furniture and weather are there already, so leave those out.
- "name": one or two plain words for one single thing, such as "cat" or "alarm clock". What it is, not how big or how angry it is.
- Whatever does something in a line has to be there: if the milk turns into a worm, there is a "milk carton" and a "worm".
- "alive": true if it acts like a character: it speaks, chases or looks at somebody. Then it gets a face.
- "looks": what it is made of, from the biggest part to the smallest, each with its color.
At most four, the most important first."""

DIRECT = """You are the director of a cartoon. For one line at a time you choose what is seen.
- "a_picture": in one short sentence, what we see happen. Show the line itself, as big and silly as you can.
- "b_place": bedroom, kitchen, bathroom, living room, street, car (sitting in it), laundry room, park, school, office, shop, space, sea, inside the body or nowhere. Stay where the story is, until it goes somewhere else. "nowhere" is a bright background for a thought or a joke.
- "c_night": true if it is dark.
- "d_who": you, mom, dad, grandma, kid, friend, boss or nobody. "you" is the hero. "nobody" if only the thing matters.
- "e_does": what that person does: stands, walks, runs, jumps, falls, points, holds, eats, throws, hides (behind a box), sleeps, shakes, cheers, \
cries, thinks, looks closely, panics, hugs or is stuck (in a basket). "holds", "eats", "throws" and "hugs" are done with the thing.
- "f_feels": their face: happy, scared, angry, sad, surprised, tired, disgusted, proud, embarrassed or calm.
- "g_thing": the thing in the picture, or "nothing".
- "h_thing_does": what the thing does: sits, falls (from above), flies in, grows, shrinks, shakes, spins, floats away, chases (the person), hits (the \
person), swallows (what lies there), melts, hides, multiplies, explodes, burns, stinks, splashes, talks, jumps, runs, breaks or glows. "sits" only if it really does nothing.
- "i_thing_feels": its face, if it is alive.
- "j_size": how big the thing is: small, big or giant. "giant" when it is scary or too much.
- "k_camera": "close on face" for a feeling, "close on thing" to look at it, "shake" for a shock, "zoom out" to show how many or how big, \
"zoom in" for a surprise, otherwise "push in".
- "l_word": the one word of the line at which it happens, copied from the line.
- "m_shout": a sound or a shout in big letters over the picture, such as "CRASH!" or "NO!", at most 8 letters. Usually empty.
Each picture must differ from the one before in what is done, and in the camera."""
# The same story as in STORY, directed.
SHOWN = [("You forgot to feed the cat.", "The cat stares at you, and you see the empty bowl.", "kitchen", False, "you", "stands", "surprised", "cat", "sits", "angry",
          "big", "zoom in", "cat", ""),
         ("Then it sits on your face. At three in the morning.", "The cat drops onto you from above in the dark.", "bedroom", True, "you", "sleeps",
          "tired", "cat", "falls", "calm", "giant", "shake", "face", "THUD"),
         ("It pushes your cup off the table. And it looks right at you.", "Close up, the cup breaks.", "kitchen", False, "nobody", "stands",
          "calm", "cup", "breaks", "calm", "big", "close on thing", "cup", "CRASH!"),
         ("And now there are nine cats. You only have one cat.", "Cats pop up all around you.", "kitchen", False, "you", "panics",
          "scared", "cat", "multiplies", "angry", "big", "zoom out", "nine", ""),
         ("You had one job.", "The giant cat speaks to you.", "kitchen", False, "you", "stands", "embarrassed", "cat", "talks", "angry", "giant",
          "push in", "job", "")]

DRAW = """You draw things for a cartoon by sticking simple shapes together, the way a child builds something. Each line is one part:
name: shape, color, size and form, surface, on OTHER PART at PLACE, behind, turn
- The first line is the biggest part, and it is not on anything. Every other part is stuck on a part that was named before.
- shape: oval, box, triangle (points up), dome (half a ball, flat below), bowl (half a ball, flat on top), drop, star, heart.
- color: white, light grey, grey, dark grey, black, red, dark red, orange, yellow, cream, tan, brown, dark brown, pink, hot pink, light purple, purple, \
dark purple, light blue, blue, dark blue, teal, light green, green, dark green. Parts that touch need different colors.
- size: tiny, small, medium, big, huge, or "same": as wide as the part it is stuck on.
- form: round, wide, tall, long (like a snake lying down), thin (like a stick standing up).
- surface, only if it is not plain: furry, feathered, scaly, spotted, striped, wooden, checked, shiny.
- place: middle, top, bottom, left, right, top left, top right, bottom left, bottom right. "both sides", "both top corners" and "both bottom corners" draw \
it twice, and what is stuck on such a pair is drawn twice too. "inside top", "inside bottom", "inside left", "inside right", "inside top left" and "inside \
top right" are for what lies on the part, such as a window or a spot.
- "behind" only if it is behind that part. The turn only if it is not straight: leans left, leans right, upside down.
How a good drawing is made:
1. What makes everybody see at once what it is? Ears and a tail for a cat, a handle for a cup, wheels for a car. Make that big.
2. Animals that walk, swim or crawl are drawn from the side, with the head on the left.
3. Flat things that are seen from the side, such as a propeller, a table top or the brim of a hat, are long.
4. 5 to 9 parts. If it is a living thing, call its head "head" and draw no eyes, nose or mouth: the face is added later."""
SIZES_OF = {"tiny": 36, "small": 75, "medium": 125, "big": 200, "huge": 290}
FORMS = {"round": (1, 1), "wide": (1, 0.62), "tall": (0.62, 1), "long": (1, 0.24), "thin": (0.2, 1)}
WHERE = {"middle": (0, 0), "top": (0, -1), "bottom": (0, 1), "left": (-1, 0), "right": (1, 0), "top left": (-1, -1), "top right": (1, -1),
         "bottom left": (-1, 1), "bottom right": (1, 1)}
INSIDE = {"inside top": (0, -1), "inside bottom": (0, 1), "inside left": (-1, 0), "inside right": (1, 0), "inside top left": (-1, -1), "inside top right": (1, -1)}
PAIRS = {"both sides": ("left", "right"), "both top corners": ("top left", "top right"), "both bottom corners": ("bottom left", "bottom right")}
TURNS = {"straight": 0, "leans left": -28, "leans right": 28, "upside down": 180}
# Things that are taken apart in this way, to show how it is done.
APART = {
    "cat": ["body: oval, orange, big tall", "belly: oval, cream, medium tall, on body at middle", "tail: oval, orange, big thin, on body at right, behind, leans right",
            "head: oval, orange, big wide, on body at top", "ears: triangle, dark brown, small tall, on head at both top corners, behind",
            "feet: oval, cream, small wide, on body at both bottom corners"],
    "coffee cup": ["cup: box, white, big tall", "coffee: oval, dark brown, same long, on cup at top", "handle: oval, light grey, medium round, on cup at right, behind",
                   "stripe: box, red, same long, on cup at middle"],
    "duck": ["body: oval, yellow, huge wide", "wing: oval, orange, medium wide, on body at middle", "tail: triangle, yellow, small round, on body at top right, behind, leans right",
             "head: oval, yellow, medium round, on body at top left", "beak: oval, orange, small wide, on head at left"],
    "car": ["car: box, red, huge wide", "window: dome, light blue, big wide, on car at top, behind", "wheels: oval, black, medium round, on car at both bottom corners",
            "lamp: oval, yellow, small tall, on car at left"]}

LOOK = """This is a simple cartoon drawing of one thing. What is it?
- "a_parts": the parts you see, in a few words.
- "b_name": what it is, in one or two words. Give your best guess."""


def form(**fields):
    """A form with these fields: str, bool, int or a list of what may be chosen."""
    kinds = {str: "string", bool: "boolean", int: "integer"}
    return {"type": "object", "required": sorted(fields), "properties": {
        name: {"type": "string", "enum": kind} if isinstance(kind, list) else kind if isinstance(kind, dict) else {"type": kinds[kind]}
        for name, kind in sorted(fields.items())}}


def rows(shape, least, most):
    return {"type": "array", "minItems": least, "maxItems": most, "items": shape}


def shot_form(things, done={}):
    """What can be chosen for one picture, without what is used up."""
    left = {k: [c for c in choices if c not in done.get(k, ())] for k, choices in (("e_does", ACTS), ("h_thing_does", MOVES), ("k_camera", CAMERAS))}
    return form(a_picture=str, b_place=PLACES, c_night=bool, d_who=PEOPLE, e_does=left["e_does"], f_feels=FEELINGS, g_thing=[*things, "nothing"],
                h_thing_does=left["h_thing_does"], i_thing_feels=FEELINGS, j_size=SIZES, k_camera=left["k_camera"], l_word=str, m_shout=str)


def place_of(line):
    """The place that a line names, or ""."""
    said = set(shorts.bare(line).split())
    return next((place for place, hints in HINTS.items() if said & set(hints.split())), "")


def one(word):
    """Without the s at the end: cats is cat, but glass stays glass."""
    return re.sub(r"(?<=[^s])s$", "", word)


def worn_out(lines, allowed=""):
    """The words that two lines have used already. A small model that has said "glass" twice says it for ever."""
    allowed, count = {one(w) for w in shorts.bare(allowed).split()}, {}
    for line in lines:
        for word in {one(w) for w in shorts.bare(line).split() if len(w) > 2 and w not in COMMON}:
            count[word] = count.get(word, 0) + 1
    return sorted(word for word, times in count.items() if times > 1 and word not in allowed)


# When a line says how something moves, that is what must be seen.
MOVING = {"swallows": r"\b(swallow|gobble|devour|eat)s?\b|drinks", "grows": r"grow|swell|gets? (big|huge|giant)", "shrinks": r"shrink", "falls": r"\bfalls?\b|drops? ", "flies in": r"\bfl(y|ies)\b", "melts": r"melt",
          "explodes": r"explod|bursts?\b", "breaks": r"\bbreaks?\b|shatter|cracks?\b", "jumps": r"\b(jump|hop|leap|climb)s?\b", "chases": r"chas|follows?\b",
          "runs": r"\b(run|drive|roll|race)s?\b|escap", "spins": r"\b(spin|dance)", "shakes": r"shiver|trembl|shak", "hides": r"\bhid(es?|ing)\b|sneak"}
CLOSE = ("close on face", "close on thing")


# The same for "you", when a line says what you do.
DOING = {"is stuck": r"^\W*now you\b.*\b(in|inside|into) (the|a|an|its|your|my)\b.*\b(basket|box|jar|bag|drawer|machine|carton|fridge|cage|bowl|closet|bin|can)\b",
         "hugs": r"\bhug (it|the|your|him|her)\b|(give|here is|gets?).{0,20}\bhug\b", "throws": r"^\W*\w* ?\w* ?(throw|toss)", "eats": r"\b(eat|drink|swallow)\b",
         "holds": r"\b(grab|hold|pick up|carry)\b", "runs": r"\brun\b", "hides": r"\bhide\b", "sleeps": r"\b(sleep|fall asleep)\b"}


def doing(line):
    """What "you" do, if the line says so."""
    about = re.match(r"(so|then|now|and|but|fine|okay)?\W*(you\b|here is)", line, re.I) and not re.search(r"\b(not|never|n't|no)\b", line, re.I)
    return next((act for act, look in DOING.items() if about and re.search(look, line, re.I)), "")


def moving(line, name):
    """How the thing moves, if the line is about the thing and says so."""
    about = re.match(rf"(the |your |then |now |and |so |suddenly,? )*({re.escape(name)}|it)\b(.*)", line, re.I) if name else None
    return next((move for move, look in MOVING.items() if about and move in MOVES and re.search(look, about[3], re.I)), "")


def put_on(line):
    """What the thing puts on in this line."""
    if not re.search(r"\b(wear|puts? on|dress|with an?|in an?)", line, re.I) or re.search(r"\byou (wear|put)", line, re.I):
        return []
    return [name for name, look in WEARS.items() if re.search(look, line, re.I)]


def used_up(choices, line):
    """What was just seen, except what the line itself says: "You run" needs somebody who runs, also twice in a row."""
    return {c for c in choices if not re.search(r"\b" + re.escape(re.sub(r"(es|s)$", "", c.split()[0])), line.lower())}


NICKNAME = r"\byou (little|big|silly|stupid|old|tiny|dirty|smelly)\b.*"


def meant(say, chosen, cast, last, trouble=""):
    """The thing that a line is about. A small model keeps showing the first one, also when the milk has become a puddle."""
    if not chosen:
        return chosen
    if trouble in cast and re.search(NICKNAME, say, re.I):
        return trouble  # "You little monster" is no monster, but the sock that is talked to.
    if re.match(r"((then|and|now|so|but|suddenly|at first),? )*it\b", say.lower()):  # "It chases you" is whatever was there just now.
        return trouble if trouble in cast else last if last in cast else chosen
    said = {word.rstrip("s") for word in shorts.bare(say).split()}
    heard = {name: sum(word.rstrip("s") in said for word in name.split()) for name in cast}
    if heard.get(trouble):
        return trouble  # "The milk pulls the seatbelt through the steering wheel" is about the milk.
    best = max(heard.values())
    return chosen if not best or heard[chosen] == best else next(name for name in cast if heard[name] == best)


def one_of(choices):
    return "(" + "|".join(sorted(choices, key=len, reverse=True)) + ")"


NAME = "([a-z][a-z ]{1,20})"
PART = (f"{NAME}: {one_of(KINDS)}, {one_of(COLORS)}, {one_of([*SIZES_OF, 'same'])} {one_of(FORMS)}(, {one_of(SURFACES)})?"
        f"(, on {NAME} at {one_of([*WHERE, *PAIRS, *INSIDE])}(, behind)?)?(, {one_of([t for t in TURNS if t != 'straight'])})?")
DETAIL = """Now give it more to look at, so that it seems real. Do not repeat the parts that are there.
- "a_part": the part whose surface matters most; and "a_surface": what a real {name} is covered with there. "plain" if it is smooth.
- "b_parts": 2 to 5 new small parts that a real {name} has, {ideas}. Stick each on the part where it belongs, and choose another color than that part has. \
Give each its own name."""
IDEAS = {True: "such as toes, inner ears, whiskers, a tail tip, horns, a collar or a spot", False: "such as a lamp, a handle, a button, a stripe, a label, a lid or a crack"}
DRAWING = form(parts=rows({"type": "string", "pattern": f"^{PART}$"}, 4, 10))


# ---- What the code can see is wrong. Each fault is told in words that help to do it better. ----

EMPTY = re.compile(r"\b(chaos|lesson|reminder|journey|adventure|nightmare|disaster|regrets?|moral|realize[sd]?|remember that|learn(ed|s)?|imagine|welcome|"
                   r"in this video|did you know|scene|let's|story|stress(ful)?|feels? like|important)\b", re.I)


def line_fault(say, first=False, others=()):
    """What is wrong with one line of a story, or ""."""
    count = len(say.split())
    if count > 14:
        return f"It has {count} words. Say it in at most 12."
    if count < 2 and first:
        return "It is too short to understand."
    if first and not re.search(r"\b(you|your|you're|you've)\b", say, re.I):
        return 'Line 1 has to happen to "you": begin with You or Your. Tell only the first thing that goes wrong, in at most 9 words.'
    if first and "?" in say:
        return "Line 1 is a question. Say what goes wrong instead."
    if found := EMPTY.search(say):
        return f'"{found[0]}" cannot be filmed. Say what happens instead: who does what, or what moves.'
    if any(shorts.bare(say) == shorts.bare(other) for other in others):
        return "Another line says this already. Let something new happen."
    return ""


def copied(say, others):
    """Whether a line, or a longer sentence in it, is mostly one of the others."""
    for part in [say, *re.split(r"[.!?]+", say)]:
        said = set(shorts.bare(part).split())
        if len(said) > (2 if part == say else 4) and any(len(said & set(shorts.bare(other).split())) >= 0.75 * len(said) for other in others):
            return True
    return False


def box_of(shape):
    return shape["x"] - shape["w"] / 2, shape["y"] - shape["h"] / 2, shape["x"] + shape["w"] / 2, shape["y"] + shape["h"] / 2


FACE = re.compile(r"\b(eyes?|eyelids?|pupils?|mouth|smile|nose|eyebrows?|shadow|background|ground)\b")


def told(parts):
    return json.dumps({"parts": parts})


def build(parts):
    """The shapes on the sheet for parts that are stuck to each other."""
    shapes = []
    for line in parts:
        if not (read := re.fullmatch(PART, " ".join(line.lower().split()).rstrip("."))):
            continue  # Only an old Ollama lets such a line through.
        name, kind, color, big, shaped, _, surface, _, onto, place, behind, _, turn = read.groups()
        if FACE.search(name):
            continue
        found = [s for s in shapes if s["part"] == onto] or shapes[:1]
        wide, high = FORMS[shaped]
        spots = [(on, spot) for on in found for spot in PAIRS.get(place, (place or "middle",))] if len(found) < 2 else \
            [(on, PAIRS.get(place, (place or "middle",))[0]) for on in found]
        for number, (on, spot) in enumerate(spots or [(None, "middle")]):
            size = SIZES_OF.get(big) or (on["w"] / wide if on else SIZES_OF["big"])
            w, h, x, y = size * wide, size * high, 200.0, 200.0
            to_x, to_y = {**WHERE, **INSIDE}[spot]
            if len(found) > 1 and on["x"] > found[0]["x"]:  # The right one of a pair mirrors the left one.
                to_x = -to_x
            if on:
                rounded = on["kind"] in ("oval", "drop", "dome", "heart")
                corner = 1 if not (to_x and to_y) else 0.72 if rounded else 0.68  # The edge of a round part is nearer at its corners.
                if spot in INSIDE:
                    x, y = on["x"] + to_x * on["w"] * 0.25 * corner, on["y"] + to_y * on["h"] * 0.27 * corner
                else:  # Its middle lies a little outside the edge, so that the two overlap and still can be told apart.
                    x = on["x"] + to_x * (on["w"] / 2 * corner + w * 0.22)
                    y = on["y"] + to_y * (on["h"] / 2 * corner + h * (0.22 if big != "same" else 0))
            leans = TURNS.get(turn, 0)
            shape = {"part": name, "kind": kind, "x": round(x), "y": round(y), "w": round(w), "h": round(h), "color": COLORS[color], "surface": surface or "",
                     "tilt": -leans if number == 0 and len(spots) == 2 else leans}
            if on and behind:
                shapes.insert(next(n for n, s in enumerate(shapes) if s is on), shape)
            else:
                shapes.append(shape)
    return shapes


def drawing_faults(shapes):
    """What is wrong with a drawing, as far as numbers can tell."""
    if len({s["part"] for s in shapes}) < 3:
        return ["It has too few parts. Add the parts that make it easy to recognize."]
    faults = []
    for number, shape in enumerate(shapes):
        a = box_of(shape)
        for cover in shapes[number + 1:]:
            b = box_of(cover)
            if b[0] <= a[0] and b[1] <= a[1] and b[2] >= a[2] and b[3] >= a[3] and cover["kind"] in ("box", "oval"):
                faults.append(f'"{shape["part"]}" cannot be seen: "{cover["part"]}" is bigger and covers it. Choose another place for it, or another size.')
                break
            if a[0] <= b[0] and a[1] <= b[1] and a[2] >= b[2] and a[3] >= b[3] and shape["color"] == cover["color"]:
                faults.append(f'"{cover["part"]}" cannot be seen: it has the same color as "{shape["part"]}" behind it.')
                break
    return list(dict.fromkeys(faults))[:4]


def tinted(shapes, looks):
    """A drawing in the color this story gives it: a green puddle, although the one in the sketchbook is blue."""
    first = shorts.bare(looks.split(",")[0])
    color = next((c for c in sorted(COLORS, key=len, reverse=True) if re.search(rf"\b{c}\b", first)), None)
    if not color:
        return shapes
    most = max(shapes, key=lambda s: s["w"] * s["h"])["color"]
    new = [{**s, "color": COLORS[color]} if s["color"] == most else s for s in shapes]
    return new if drawing_faults(new) == drawing_faults(shapes) else shapes


class Sketchbook:
    """What can be drawn already: the teacher's drawings, and Spedicus's own that somebody recognized."""

    def __init__(self, home):
        self.file = Path(home) / "sketchbook.json"
        self.recipes = json.loads((Path(__file__).with_name("stage") / "sketchbook.json").read_text(encoding="utf-8"))
        # Some were drawn with exact numbers; most are lists of parts, which can be built on.
        self.given = {name: drawn if isinstance(drawn[0], dict) else build(drawn) for name, drawn in self.recipes.items()}
        try:
            made = json.loads(self.file.read_text(encoding="utf-8"))
            self.own = {name: build(drawn) for name, drawn in made.items()}
            self.recipes.update(made)
        except (OSError, ValueError, AttributeError, TypeError):
            self.own = {}
        self.recipes = {name: drawn for name, drawn in self.recipes.items() if isinstance(drawn[0], str)}

    def find(self, name):
        """The shapes of a thing by this name, or of the plain thing: a cat for "hungry cat"."""
        known, plain = {**self.given, **self.own}, " ".join(name.lower().split())
        for tried in (plain, plain.rstrip("s"), plain.split()[-1] if plain else "", plain.split()[-1].rstrip("s") if plain else ""):
            if tried in known:
                return known[tried]
        return next((drawn for full, drawn in known.items() if plain in full.split()), None)  # "milk" is the milk carton.

    def keep(self, name, parts):
        name = " ".join(name.lower().split())
        self.own[name], self.recipes[name] = build(parts), list(parts)
        draft = self.file.with_suffix(".tmp")
        draft.write_text(json.dumps({n: self.recipes[n] for n in self.own}, ensure_ascii=False), encoding="utf-8")
        draft.replace(self.file)


class Cartoon(shorts.Line):
    """Makes one cartoon. The voice, the music, the captions and the checks come from the assembly line."""

    book, drawn, ending, kept_wishes, trouble, wants, shape = None, None, ENDING, "", "", "", ""

    # 1. The story

    def story(self, idea, seconds):
        """First the shape, then a plan with the ending, then every line towards that ending. Then he reads it through."""
        self.box.tell("1. Making up the story.")
        base = f"{ROLE}\n\n{STORY}{self.kept_wishes}"
        first, name = self.begin(base, idea)
        when, asks, beats, old, told = SHAPES[name]
        beats = [(key.strip('*"'), what, '"' in key) for key, what in beats if seconds >= 30 or "*" not in key]
        told = [say for (key, _), say in zip(SHAPES[name][2], told) if seconds >= 30 or "*" not in key]
        fields = [f"{n:02}_{key}" for n, (key, *_) in enumerate(beats, 1)]
        # What stays the same goes into the role, so that the model has to read it only once.
        role = (f"{base}\n\nThis time the shape of the story is: {name}. What each line is for:\n"
                + "\n".join(f"{field}: {what}." for field, (_, what, _) in zip(fields, beats))
                + f"\n\nAn example. Idea: {old['idea']}\n" + "\n".join(f"The {part}: {old[part]}" for part in asks) + "\n"
                + json.dumps(dict(zip(fields, told)), indent=0) + "\n\nThat example is used up: never take its lines, its things or its jokes. Now a new cartoon.")
        plan = self.plan(role, idea, first, name)
        self.shape, self.trouble, self.wants = name, plan["thing"], plan["goal"]
        request = f"Idea: {idea}\n" + "\n".join(f"The {part}: {plan[part]}" for part in asks) + f"\n{fields[0]}: {first}\n\n"
        self.box.tell(f"1. Writing the {len(fields)} lines.")
        made = self.ask(role, f"{request}Now write the lines {fields[1]} to {fields[-1]}. Each one is caused by the line before it, and has 4 to 12 words.",
                        form(**dict.fromkeys(fields[1:], str)), steady=False)
        says = [first, *(self.clean(made[field]) for field in fields[1:])]
        self.box.tell("1. Reading it through.")
        says = self.mend(role, request, fields, beats, says, told)
        says = self.read_through(role, request, fields, beats, says, told)
        says = self.end(role, request, fields, says, told, plan)
        visitor = plan.get("visitor", plan["thing"])
        lines = [{"say": say, "who": visitor if speaks else "narrator"} for say, (_, _, speaks) in zip(says, beats) if say]
        if len(lines) < 6:
            raise shorts.ShortError("The story did not work out. Try again, or describe the idea in more words.")
        return self.proofread(lines)

    def begin(self, base, idea):
        """Line 1, and the shape that fits the idea."""
        shapes, fault = "\n".join(f"- {name}: {about[0]}" for name, about in SHAPES.items()), ""
        for go in range(TRIES):
            self._go_on()
            made = self.ask(base, f"Idea: {idea}\n\nThe shapes that a story can have:\n{shapes}\n\nFill in:\n- \"a_first\": line 1, the idea itself happening to \"you\". "
                                  f"Begin with You or Your, at most 9 words.\n- \"b_shape\": the shape that fits this idea best.{fault}",
                            form(a_first=str, b_shape=list(SHAPES)))
            first = self.clean(made["a_first"])
            if not (wrong := line_fault(first, True)):
                break
            fault = f"\nYour last line 1 was \"{first}\". {wrong}"
        return first, made["b_shape"]

    def plan(self, role, idea, first, name):
        """What comes back all the time, and how it ends: who knows the end writes towards it."""
        _, asks, _, old, told = SHAPES[name]
        offered = {"visitor": VISITORS, **({"goal": random.Random(idea).sample(WANTS, 6)} if name == "it wants something" else {})}  # Another idea, other wishes.
        kinds, fault = {f"{'abcd'[n]}_{part}": offered.get(part, str) for n, part in enumerate(asks)}, ""
        for go in range(TRIES):
            self._go_on()
            made = self.ask(role, f"Idea: {idea}\nLine 1: {first}\n\nMake the plan first. Fill in short words:\n"
                            + "\n".join(f"- \"{field}\": {asks[field[2:]]}." + (f" Choose one of: {'; '.join(kind)}." if isinstance(kind, list) else "") for field, kind in kinds.items()) + fault, form(**kinds), steady=False)
            plan = {field[2:]: self.clean(value) for field, value in made.items()}
            plan["thing"] = re.sub(r"^(the|a|an|your|my) ", "", plan["thing"].strip(" .").lower())
            known = {one(w) for w in shorts.bare(f"{idea} {first}").split()}
            wrong = (len(plan["thing"].split()) > 3 and "The thing is one or two plain words."
                     or name == "it wants something" and not known & {one(w) for w in shorts.bare(plan["thing"]).split() if w not in COMMON}
                     and f"There is no {plan['thing']} in the idea. Take a thing that the idea names, even if it is not alive: it comes to life."
                     or plan["thing"] == old["thing"] and "That thing is taken from the example. Take one that fits this idea."
                     or not re.match(r"Now\b.*\byou", plan["ending"]) and 'The ending begins with "Now", and it says what happens to "you".'
                     or line_fault(plan["ending"]) or copied(plan["ending"], told) and "That ending is taken from the example. Make up your own.")
            if not wrong:
                break
            fault = f"\nYour last plan was {json.dumps(plan)}. {wrong}"
        return plan

    def clean(self, say):
        return re.sub(r"^[\w ]{2,20}:\s+", "", " ".join(say.split())).strip('" ')

    def fault_of(self, say, others, told, speaks):
        """What code can see is wrong with a line, next to the others and the example, or ""."""
        plain = re.sub(r"[\"“].*?[\"”]|(?<!\w)'.*?'(?!\w)", "", say)  # What somebody says inside a line may have an "I".
        return (line_fault(say, False, others) or copied(say, told) and "That is taken from the example. Make up your own."
                or not speaks and re.search(r"\b(I|I'm|I'll|my|me)\b", plain) and 'This line is told to "you". Do not say "I".'
                or copied(say, others) and "That is almost the same as another line. Something new has to happen." or "")

    def mend(self, role, request, fields, beats, says, told):
        """Lines with a fault that code can see are written again, with the whole story around them. What stays wrong is left out."""
        for at in range(1, len(says) - 1):  # The last line is written later.
            for go in range(TRIES):
                others = [s for n, s in enumerate(says) if s and n != at]
                if not (wrong := self.fault_of(says[at], others, told, beats[at][2])):
                    break
                says[at] = self.again(role, request, fields, beats, says, at, wrong, told) or says[at] if go < TRIES - 1 else ""
        return says

    def read_through(self, role, request, fields, beats, says, told):
        """He reads his story like a stranger would. The line that fits worst is written once more."""
        kept = [n for n, say in enumerate(says[:-1]) if say]
        self._go_on()
        made = self.ask("You read a short cartoon story carefully, like a strict teacher.", "\n".join(f"{n}. {says[at]}" for n, at in enumerate(kept, 1))
                        + "\n\nIn a good story each line is caused by the line before it. Which one line fits worst: it has nothing to do with the line before, or nobody can "
                          "picture it? \"a_line\" is its number, \"b_why\" says why in at most 12 words.",
                        form(a_line=[str(n) for n in range(2, len(kept) + 1)], b_why=str))
        at = kept[int(made["a_line"]) - 1]
        says[at] = self.again(role, request, fields, beats, says, at, made["b_why"], told) or says[at]
        return says

    def again(self, role, request, fields, beats, says, at, wrong, told):
        """One line of the story, written once more: the first of two new tries that has no fault, or ""."""
        story = "\n".join(f"{field}: {'...' if n == at else say}" for n, (field, say) in enumerate(zip(fields, says)) if n and (say or n == at))
        before, after = next(s for s in reversed(says[:at]) if s), next((s for s in says[at + 1:-1] if s), "")
        self._go_on()
        made = self.ask(role, f"{request}{story}\n\nOnly {fields[at]} is missing: {beats[at][1]}. The last try was \"{says[at]}\" {wrong}\nWrite {fields[at]} in two new ways, "
                              f"both different from the last try. It is caused by \"{before}\"" + (f" and it leads to \"{after}\"" if after else "") + ".",
                        form(a_one=str, b_two=str), steady=False)
        others = [s for s in says if s]
        return next((say for say in map(self.clean, made.values()) if not self.fault_of(say, others, told, beats[at][2])), "")

    def end(self, role, request, fields, says, told, plan):
        """The last line matters most, so there are several to choose from, now that everything before it is known."""
        story = "\n".join(f"{field}: {say}" for field, say in zip(fields[1:-1], says[1:-1]))
        self._go_on()
        made = self.ask(role, f"{request}{story}\n\nOnly the last line is missing. It began with \"{says[0]}\" The last line turns exactly that around: \"you\" are where "
                              f"the {plan['thing']} was, or somebody does to you what you did. Write three different last lines. Each begins with \"Now\", says \"you\", and "
                              "can be filmed. Then choose the funniest one that follows from the line before it.",
                        form(a_one=str, b_two=str, c_three=str, d_best=["one", "two", "three"]), steady=False)
        offered = {"one": made["a_one"], "two": made["b_two"], "three": made["c_three"]}
        for say in (offered.pop(made["d_best"]), *offered.values(), says[-1], plan["ending"]):
            say = self.clean(say)
            if say.startswith("Now") and re.search(r"\byou", say) and not (line_fault(say, False, says[:-1]) or copied(say, [*told, *says[:-1]])):
                return [*says[:-1], say]
        return says

    def proofread(self, lines):
        """Slips of grammar are heard at once when a voice reads them. One is looked for at a time, and only a small correction counts."""
        lines = list(lines)
        for _ in range(2):
            told = "\n".join(f"{n}. {line['say']}" for n, line in enumerate(lines, 1))
            made = self.ask("You correct the grammar of short spoken lines.", f"{told}\n\nIs there a line with wrong grammar, such as a wrong verb? \"a_line\" is its number, "
                            "or \"none\". \"b_correct\" is that line corrected, or empty.", form(a_line=["none", *map(str, range(1, len(lines) + 1))], b_correct=str))
            if made["a_line"] == "none":
                break
            at, say = int(made["a_line"]) - 1, re.sub(r"^\d+\. *", "", self.clean(made["b_correct"]))
            near = difflib.SequenceMatcher(None, shorts.bare(lines[at]["say"]).split(), shorts.bare(say).split()).ratio()
            if near < 0.7 or near == 1 or line_fault(say, at == 0):
                break
            lines[at] = {**lines[at], "say": say}
        return lines

    # 2. What has to be drawn

    def cast(self, lines):
        self.box.tell("2. Choosing what has to be drawn.")
        said = "\n".join(f"{l['who']}: {l['say']}" for l in lines)
        main = f"\nThe {self.trouble} makes the trouble and is in the whole story, so it comes first. It keeps one name and one look." if self.trouble else ""
        found = self.ask(ROLE, f"{CAST}{main}\n\n{said}", form(things=rows(form(alive=bool, looks=str, name=str), 1, 4)))["things"]
        cast = {}
        if self.trouble:  # Whoever makes the trouble is in every scene, so it is one thing that looks the same all the time.
            same = [t for t in found if set(shorts.bare(t["name"]).split()) & set(shorts.bare(self.trouble).split())]
            cast[self.trouble] = {"alive": True, "looks": same[0]["looks"] if same else self.trouble}
            found = [t for t in found if t not in same]
        for thing in found:
            name = " ".join(re.findall(r"[a-z'-]+", thing["name"].lower())[:3])
            if name and name not in cast and name not in (*PEOPLE, *PLACES, *SIZES):
                cast[name] = {"alive": thing["alive"], "looks": thing["looks"]}
        heard = f" {shorts.bare(' '.join(l['say'] for l in lines))} "
        for name in (*self.book.given, *self.book.own):  # What can be drawn already costs nothing.
            if re.search(rf"\b{re.escape(name)}s?\b", heard) and name not in cast and len(cast) < 6 and not any(name in n for n in cast):
                cast[name] = {"alive": False, "looks": ""}
        last = None
        for line in lines:  # Whoever speaks and is no person is a thing with a face.
            who = line["who"]
            if who not in PEOPLE and who != "narrator":
                near = next((n for n in cast if n in who or who in n), last)  # "The giant" is the worm that was there just now.
                line["who"] = near or "narrator"
                if near:
                    cast[near]["alive"] = True
            last = next((n for n in cast if n in line["say"].lower()), last)
        return cast

    # 3. Drawing, and looking at it without knowing what it should be

    def draw_thing(self, name, looks, alive):
        """The shapes of a thing, and whether they were recognized."""
        looks = ", ".join(look.strip() for look in looks.split(",") if not FACE.search(look.lower())) or name  # The stage adds the face.
        if known := self.book.find(name):
            parts = self.book.recipes.get(name, [])
            if name in self.book.own and len(parts) < MOST_PARTS:  # Its own drawings get better every time they are used.
                self.book.keep(name, self.detail(name, looks, parts, name, alive))
                known = self.book.find(name)
            return known if name in self.book.own else tinted(known, looks), True
        examples = "\n\n".join(f"Example, {n}:\n{told(parts)}" for n, parts in APART.items())
        wish, best, seen = f"\n\nNow draw: {name}\nIt looks like this: {looks}" + ("\nIt is alive, so it needs a head or one big part for its face." if alive else ""), None, ""
        like = self.ask(ROLE, f"You are going to draw: {name}\nIt looks like this: {looks}\n\nThese are things you can draw already: {', '.join(self.book.recipes)}.\n\nFill in: \"a_like\", the one "
                              f"of them that is the same kind of thing and has the same shape as a {name}; \"b_change\", in a few words, which parts must be different so that everybody sees that it is a "
                              f"{name}.", form(a_like=list(self.book.recipes), b_change=str))
        wish += (f"\n\nA {name} is a bit like the {like['a_like']}, which you draw like this:\n{told(self.book.recipes[like['a_like']])}\n"
                 f"Start from that, and change this: {like['b_change']}")
        advice = ""
        for number in range(1, TRIES + 1):
            self._go_on()
            self.box.tell(f"3. Drawing: {name}" + (f", try {number}" if number > 1 else "") + ".")
            parts = self.ask(ROLE, f"{DRAW}\n\n{examples}{wish}{advice}", DRAWING, steady=number == 1)["parts"]
            shapes = build(parts)
            if faults := drawing_faults(shapes):
                best = best or shapes
                if len(faced := [n for line in parts if FACE.search(n := line.split(":")[0].lower())]) > 1:
                    faults = [f"Leave out {', '.join(dict.fromkeys(faced))}: the face is added by itself later. Draw what else a {name} has."] + \
                        [f for f in faults if "too few" not in f]
                advice = f"\n\nThis was a try: {told(parts)}\nWhat is wrong with it:\n" + "\n".join(f"- {f}" for f in faults) + "\nDraw it again, better."
                continue
            picture = self.draw_sheets([shapes])[0]
            seen = self.name_it(picture)
            if not seen:  # A model without eyes.
                return shapes, False
            if self.same(seen, name) or self.pick_it(picture, name, seen):
                parts = self.detail(name, looks, parts, seen, alive)
                self.book.keep(name, parts)
                return build(parts), True
            best = shapes
            advice = (f"\n\nThis was a try: {told(parts)}\nSomebody looked at it and thought it was: {seen}. "
                      f"Which parts make everybody see that it is a {name}? Draw those bigger and in the right place.")
        return best, False

    def detail(self, name, looks, parts, seen, alive=False):
        """A drawing with more to look at, if it can still be recognized as well as the plain one."""
        self._go_on()
        self.box.tell(f"3. Adding details to the {name}.")
        more = self.ask(ROLE, f"{DRAW}\n\nThis is your drawing of a {name} ({looks}). Everybody recognizes it:\n{told(parts)}\n\n"
                              + DETAIL.format(name=name, ideas=IDEAS[alive]),
                        form(a_part=list(dict.fromkeys(line.split(":")[0] for line in parts)), a_surface=[*SURFACES, "plain"],
                             b_parts=rows({"type": "string", "pattern": f"^{PART}$"}, 2, 5)), steady=True)
        # The plain drawing stays as it is. It only gets surfaces and more parts.
        made = {line.split(":")[0]: words for line in parts for words in [more["a_surface"]] if line.split(":")[0] == more["a_part"] and words != "plain"}
        better = [re.sub(r"^([^,]+, [^,]+, [a-z]+ [a-z]+)(?!, (?:" + "|".join(SURFACES) + r"))", rf"\1, {made[n]}", line) if (n := line.split(":")[0]) in made else line
                  for line in parts]
        known = {line.split(":")[0] for line in parts}
        plain = drawing_faults(build(parts))
        for line in more["b_parts"]:  # Only what adds something: not twice the same, and nothing that hides or cannot be seen.
            if line.split(":")[0] not in known and ", on " in line and drawing_faults(build([*better, line])) == plain:
                better.append(line)
        if better == list(parts):
            return parts
        shapes = build(better)
        picture = self.draw_sheets([shapes])[0]
        now = self.name_it(picture)
        return better if now and (now == seen or self.same(now, name) or self.pick_it(picture, name, now)) else parts

    def name_it(self, picture):
        """What somebody sees in the picture who was not told what it should be."""
        return self.judge(picture, LOOK, form(a_parts={"type": "string", "maxLength": 120}, b_name={"type": "string", "pattern": "^[A-Za-z]+( [A-Za-z]+){0,2}$"})).get("b_name", "").strip().lower()

    def pick_it(self, picture, name, seen):
        """Whether it is the first choice among a few things, one of which is what it was taken for."""
        others = [n for n in self.book.recipes if not {*n.split()} & {*name.split()}]
        step = len(others) // 4
        names = sorted({name, seen, *others[len(name) % step::step][:4]}, key=lambda n: n[::-1])
        question = f"This is a simple cartoon drawing of one of these: {', '.join(names)}. Which one fits best?"
        return self.judge(picture, question, form(b_choice=[*names, "none of them"])).get("b_choice") == name

    def same(self, seen, name):
        if {shorts.stem(w) for w in words(seen)} & {shorts.stem(w) for w in words(name)}:
            return True
        return self.ask(ROLE, f"Somebody guessed what a drawing shows, and said: {seen}\nIt was meant to be: {name}\nIs that the same kind of thing, "
                              "or another word for it?", form(yes=bool))["yes"]

    # 4. Directing

    def direct(self, lines, cast):
        """What is seen during each line."""
        shape, shots, wearing = shot_form(cast), [], []
        examples = "\n\n".join(f"Line: {row[0]}\n" + json.dumps(dict(zip(shape["required"], row[1:]))) for row in SHOWN)
        story = "\n".join(f"{n}. {l['who']}: {l['say']}" for n, l in enumerate(lines, 1))
        things = "\n".join(f"- {name}" + (" (alive)" if thing["alive"] else "") for name, thing in cast.items())
        role = f"{ROLE}\n\n{DIRECT}\n\nExamples from another cartoon:\n\n{examples}\n\nNow this cartoon. All its lines:\n{story}\n\nThings that can be seen:\n{things}"
        for number, line in enumerate(lines, 1):
            self._go_on()
            self.box.tell(f"4. Directing line {number} of {len(lines)}.")
            before, done = "\nIt is the first picture, so it must be a shock.", {}
            if shots:  # A small model likes to repeat itself, so what was just seen is not on its lists this time.
                last = [made for _, made in shots[-2:]]
                done = {"e_does": {m["e_does"] for m in last if m["d_who"] != "nobody"}, "h_thing_does": {m["h_thing_does"] for m in last if m["g_thing"] != "nothing"},
                        "k_camera": {last[-1]["k_camera"]}}
                done = {k: used_up(used, line["say"]) for k, used in done.items()}
                before = (f"\nThe picture just before: {last[-1]['a_picture']} It was in the {last[-1]['b_place']}{', in the dark' if last[-1]['c_night'] else ''}.\n"
                          f"Now something else happens. Used up for now: {', '.join(sorted(set().union(*done.values()))) or 'nothing'}.")
            speaks = f"\n{line['who']} says this line." if line["who"] != "narrator" else ""
            speaks += f"\nWhy it happens: {line['why']}" if line.get("why") else ""
            made = self.ask(role, f"{before.strip()}\n\nLine {number}: {line['say']}{speaks}", shot_form(cast, done))
            seen = shots[-1][0] if shots else None
            if seen and re.search(r"\bleft\b.*\ball night", lines[number - 2]["say"], re.I):
                seen = {**seen, "night": False}  # What was out all night is found in the morning.
            shot = self.shot(made, line, cast, seen)
            wearing = list(dict.fromkeys([*wearing, *put_on(line["say"])]))
            shots.append(({**shot, "wears": wearing if shot["thing"] == self.trouble else []}, made))
        return [shot for shot, _ in shots]

    def shot(self, made, line, cast, before):
        """A choice that was made, put right where it cannot be drawn or where it repeats the last one."""
        thing = meant(line["say"], made["g_thing"] if made["g_thing"] in cast else "", cast, before["thing"] if before else "", self.trouble)
        spoken = shorts.bare(line["say"]).split()
        when = next((w for w in shorts.bare(made["l_word"]).split() if w in spoken), "")
        shout = re.sub(r"[^\w !?']", "", made["m_shout"]).strip().upper()
        shot = {"place": made["b_place"], "night": made["c_night"], "who": made["d_who"], "does": made["e_does"], "feels": made["f_feels"], "thing": thing,
                "thing_does": made["h_thing_does"], "thing_feels": made["i_thing_feels"], "size": made["j_size"], "camera": made["k_camera"], "when": when,
                "shout": shout if len(shout) <= 10 and shorts.bare(shout) not in ("empty", "none") else "", "alive": bool(thing) and cast[thing]["alive"],
                "speaker": "thing" if line["who"] in cast else line["who"]}
        shot["also"] = next((name for name in cast if name not in (thing, self.trouble) and not cast[name]["alive"]
                             and re.search(rf"\b{re.escape(name)}\b", re.sub(NICKNAME, "", line["say"], flags=re.I), re.I)), "")  # "The sock uses the book as a ramp" needs both.
        if before:  # The story stays where it is until a line says something else. Otherwise nobody understands where we are.
            shot["place"] = before["place"]
            shot["night"] = True if re.search(NIGHT, line["say"], re.I) else False if re.search(DAY, line["say"], re.I) else before["night"]
        shot["place"] = place_of(line["say"]) or shot["place"]
        if shot["who"] != "nobody" and shot["thing"] and (act := doing(line["say"])):
            shot["does"] = act
            if act in ("hugs", "holds", "eats", "throws"):  # It has to fit into two arms, and both have to be seen.
                shot.update(thing_does="sits", size="big" if shot["size"] == "giant" else shot["size"], camera="zoom in" if shot["camera"] in CLOSE else shot["camera"])
            if act == "is stuck":  # The end of many stories: you sit where the thing was, and it looks at you.
                shot.update(thing_does="sits", size="big", camera="zoom out", feels="embarrassed", thing_feels="happy", also="")
            if act == "hugs":
                shot.update(feels="happy", thing_feels="happy")
        for heard, feels in ((r"laugh|smil|giggl|grin", "happy"), (r"angr|furious|growl", "angry"), (r"\bcr(y|ies|ied)\b|\bsad", "sad")):
            if re.search(heard, line["say"].lower()) and not re.search(r"\byou (laugh|smil|cry)", line["say"].lower()):
                shot["thing_feels"] = feels
        if line["who"] in cast:
            shot.update(thing=line["who"], alive=True)
        elif line["who"] in PEOPLE[:-1]:
            shot["who"] = line["who"]
            if shot["does"] == "sleeps":
                shot["does"] = "points"
        if not shot["thing"] and shot["who"] == "nobody":
            shot["who"] = "you"
        if not shot["thing"] and (shot["does"] in ("holds", "eats", "throws") or shot["camera"] == "close on thing"):
            shot["does"], shot["camera"] = "looks closely" if shot["does"] in ("holds", "eats", "throws") else shot["does"], "zoom in"
        if shot["who"] == "nobody" and shot["camera"] == "close on face":
            shot["camera"] = "close on thing"
        shot["thing_does"] = moving(line["say"], shot["thing"]) or shot["thing_does"]
        if shot["thing_does"] == "swallows" and not re.search(MOVING["swallows"], line["say"], re.I):
            shot["thing_does"] = "jumps"  # Nothing is eaten that the line does not mention.
        if shot["camera"] == "close on face" and shot["thing"] and moving(line["say"], shot["thing"]):
            shot["camera"] = "zoom out"  # Something happens here, so all of it must be seen.
        if shot["thing_does"] == "hits" and shot["who"] != "nobody":
            shot.update(camera="shake", size="big")  # Who is hit has to be seen as well.
        if set(shorts.bare(shot["also"]).split()) & set(HINTS.get(shot["place"], "").split()):
            shot["also"] = ""  # The place shows it already.
        if before and shot["camera"] in CLOSE and (before["camera"] in CLOSE or before.get("near")):
            shot["camera"] = "push in" if before["camera"] != "push in" else "zoom out"
        shot["near"] = bool(before) and before["camera"] in CLOSE  # After a close picture come two that show the whole place.
        if before and shot["camera"] == before["camera"]:
            shot["camera"] = next(c for c in ("push in", "zoom in", "zoom out", "shake") if c != before["camera"] and c != "shake")
        if before and all(shot[k] == before[k] for k in ("does", "thing_does", "thing", "who")):
            if shot["thing"] and shot["who"] != "nobody":
                shot["camera"] = "zoom out" if before["camera"] != "zoom out" else "zoom in"
        return shot

    # The tools it works with

    def draw_sheets(self, drawings):
        """Pictures of single things, to look at."""
        out = self.temp / "sheets"
        out.mkdir(exist_ok=True)
        self.stage({"sheets": drawings}, out)
        small = []
        for number in range(len(drawings)):  # Small pictures are looked at much faster.
            self._ffmpeg("-i", f"sheets/sheet-{number}.jpg", "-vf", "crop=1000:1000:40:390,scale=448:448", "-frames:v", 1, "-update", 1, f"sheets/small-{number}.jpg")
            small.append((out / f"small-{number}.jpg").read_bytes())
        return small

    def stage(self, job, out):
        file = self.temp / "stage.json"
        file.write_text(json.dumps(job), encoding="utf-8")
        addons.work(self._addon("stage"), "stage", file, self._program(), out, stopping=self.box.stopping)

    # 5. Voices, filming and sound

    def speak(self, lines, voice):
        self.box.tell("5. Recording the voices.")
        cast = [VOICES[l["who"] if l["who"] in VOICES else "thing"] if l["who"] != "narrator" else (voice, 1) for l in lines]
        job = self.temp / "voice.json"
        job.write_text(json.dumps({"voice": voice, "speed": 1.08, "cast": cast, "lines": [l["say"] for l in lines]}), encoding="utf-8")
        spoken = json.loads(addons.work(self._addon("voice"), "voice", job, self.temp, stopping=self.box.stopping))
        if (length := sum(v["lasts"] + shorts.GAP for v in spoken)) > shorts.MOST:
            raise shorts.ShortError(f"The story takes {length:.0f} seconds to say, and the most is {shorts.MOST}.")
        return spoken

    def timeline(self, lines, spoken):
        """When each line is on screen, in whole pictures, and when each of its words is said."""
        out, start = [], 0.0
        for line, voice in zip(lines, spoken):
            end = round((start + voice["lasts"] + shorts.GAP) * shorts.RATE) / shorts.RATE
            out.append({"start": start, "end": end, "words": [[w, a, b] for w, a, b in shorts.word_times(line["say"], start, voice["lasts"], voice["pauses"])]})
            start = end
        return out

    def moments(self, shots, timeline):
        """[(sound, seconds)]: what is heard, at the word where play.js lets it happen."""
        cues = []
        for number, (shot, part) in enumerate(zip(shots, timeline)):
            long = part["end"] - part["start"]
            said = next((a - part["start"] for w, a, _ in part["words"] if shot["when"] and shorts.bare(w).startswith(shot["when"])), long * 0.35)
            at = part["start"] + (0.12 if number == 0 else max(0.12, min(said, long * 0.75)))
            kind = SOUNDS.get(shot["thing_does"]) if shot["thing"] else None
            if number:
                cues.append(("cut", part["start"]))
            if kind := kind or ACT_SOUNDS.get(shot["does"]):
                cues.append((kind, at))
            elif shot["shout"] or shot["camera"] == "shake":
                cues.append(("thud", at))
        return cues

    def mix(self, spoken, cues, starts, length, mood):
        self.box.tell("7. Making the music and the sounds.")
        job = self.temp / "sound.json"
        job.write_text(json.dumps({"length": length, "seed": self.topic, "mood": mood, "own": "", "places": [],
                                   "voice": [[str(self.temp / f"{n}.wav"), start] for n, start in enumerate(starts)],
                                   "cues": [[kind, at, 1, n % 5] for n, (kind, at) in enumerate(cues)]}), encoding="utf-8")
        addons.work(self._addon("voice"), "sound", job, self.temp, stopping=self.box.stopping)

    def film(self, lines, shots, spoken, mood):
        """The finished video from what was chosen."""
        timeline = self.timeline(lines, spoken)
        length = timeline[-1]["end"]
        self.mix(spoken, self.moments(shots, timeline), [t["start"] for t in timeline], length, mood)
        self.box.tell(f"8. Filming {round(length * shorts.RATE)} pictures.")
        parts = max(1, min(4, (os.cpu_count() or 2) - 1))
        self.stage({"book": self.drawn, "shots": shots, "timeline": timeline, "rate": shorts.RATE, "parts": parts}, self.temp)
        (self.temp / "words.ass").write_text(shorts.captions([l["say"] for l in lines], [{**v, "lasts": t["end"] - t["start"] - shorts.GAP} for v, t in zip(spoken, timeline)]),
                                             encoding="utf-8")
        (self.temp / "parts.txt").write_text("".join(f"file part{n}.mp4\n" for n in range(parts)), encoding="utf-8")
        self._ffmpeg("-f", "concat", "-i", "parts.txt", "-i", "mix.wav", "-vf", "ass=words.ass", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,volume=0.7", "-ar", 48000,
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", 20, "-pix_fmt", "yuv420p", "-r", shorts.RATE, "-c:a", "aac", "-b:a", "160k",
                     "-movflags", "+faststart", "-shortest", "video.mp4")
        return self.temp / "video.mp4", length

    def wrap(self, idea, lines):
        said = "\n".join(l["say"] for l in lines)
        made = self.ask(ROLE, f"This is a finished cartoon:\n{said}\n\nFill in: \"title\", under 60 characters, that says what goes wrong for \"you\" and makes "
                              "people want to see it; \"caption\", one short question to the viewers about their own life; \"hashtags\", 3 to 5 words that say what "
                              "it is about.", form(caption=str, hashtags=rows({"type": "string"}, 3, 5), title=str))
        return {"title": " ".join(made["title"].split()).strip('"')[:90], "caption": f"{made['caption'].strip()}\n\n{MADE_BY}", "hashtags": made["hashtags"], "lines": lines}

    def make(self, idea, seconds, voice, music, channel=""):
        """The whole way, from an idea to a folder with a video that is ready to post."""
        self.topic, self.book, self.drawn = idea, Sketchbook(self.box.home), {}
        wishes = [f for f in self.box.facts() if re.search(r"\b(videos?|cartoons?|films?|shorts|draw\w*|stor(y|ies)|funny|jokes?)\b", f, re.I)][:8]
        self.kept_wishes = "\nWhat the user told you to keep to:\n" + "\n".join(f"- {f}" for f in wishes) if wishes else ""
        lines = self.story(idea, seconds)
        cast = self.cast(lines)
        for name in list(cast):
            shapes, known = self.draw_thing(name, cast[name]["looks"], cast[name]["alive"])
            if shapes and (known or name == self.trouble or cast[name]["alive"]):
                self.drawn[name] = shapes
            else:  # A drawing that nobody can name only confuses. The one who makes the trouble is shown instead.
                cast.pop(name)
            if shapes and not known and name in cast:
                self.notes.append(f"I am not sure that my drawing of the {name} can be recognized.")
        shots = self.direct(lines, cast)
        lines = [*lines, {"say": self.ending, "who": "narrator"}]
        shots.append(self.goodbye(channel))
        script = self.wrap(idea, lines)
        spoken = self.speak(lines, voice)
        mood = "" if music in ("none", "effects") else music if music in sound.MUSIC else "upbeat"
        self.box.rest()  # Drawing thousands of pictures needs the memory that the chat model holds. It loads again by itself.
        video, length = self.film(lines, shots, spoken, mood)
        self.inspect(video, length)
        return self.pack(script, video, []), script, length

    def goodbye(self, channel):
        """The last picture: subscribe, with the name of the channel and its picture if there is one."""
        picture = next((f for f in (self.box.folder / "channel.png", self.box.folder / "channel.jpg") if f.is_file()), None)
        return {"place": "nowhere", "night": False, "who": "you", "does": "cheers", "feels": "happy", "thing": "", "thing_does": "sits", "size": "big",
                "alive": False, "camera": "push in", "when": "", "shout": "", "speaker": "narrator", "end": channel or "SUBSCRIBE",
                "picture": f"data:image/{'png' if picture.suffix == '.png' else 'jpeg'};base64,{base64.b64encode(picture.read_bytes()).decode()}" if picture else ""}

    def report(self):
        return "This is a made-up story. Nothing in it was looked up.\n"
