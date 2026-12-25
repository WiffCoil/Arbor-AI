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

ENDING = "Subscribe for more."
MADE_BY = "This video was made by AI."
TRIES, MOST_PARTS = 3, 16
PLACES = ["bedroom", "kitchen", "bathroom", "living room", "street", "car", "laundry room", "park", "school", "office", "shop", "space", "sea",
          "inside the body", "nowhere", "forest", "beach", "farm", "restaurant", "hospital", "garden", "bus", "roof", "hallway"]
PEOPLE = ["you", "mom", "dad", "grandma", "kid", "friend", "boss", "nobody"]
ACTS = ["stands", "walks", "runs", "jumps", "falls", "points", "holds", "eats", "throws", "hides", "sleeps", "shakes", "cheers", "cries",
        "thinks", "looks closely", "panics", "hugs", "is stuck", "pushes", "pulls", "locks the door", "knocks", "gives", "climbs", "laughs", "digs",
        "calls", "sits down"]
FEELINGS = ["happy", "scared", "angry", "sad", "surprised", "tired", "disgusted", "proud", "embarrassed", "calm"]
MOVES = ["sits", "falls", "flies in", "grows", "shrinks", "shakes", "spins", "floats away", "chases", "hits", "swallows", "melts", "hides", "multiplies",
         "explodes", "burns", "stinks", "splashes", "talks", "jumps", "runs", "breaks", "glows", "climbs on", "opens the door", "knocks at the door",
         "grabs", "hides behind", "follows", "sits in your chair", "waves"]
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
         "laundry room": "washing washer dryer laundry", "living room": "sofa couch tv television carpet living", "car": "seatbelt dashboard steering wheel driver driver's backseat windshield drives driving", "street": "street outside road bus sidewalk traffic", "park": "park bench playground", "school": "school classroom teacher",
         "office": "office meeting coworker", "shop": "shop store supermarket mall", "space": "space moon rocket planet", "sea": "sea ocean boat island",
         "inside the body": "stomach belly brain lungs",
         "forest": "forest woods jungle", "beach": "beach sand sandcastle shore", "farm": "farm barn farmer tractor", "restaurant": "restaurant waiter cafe",
         "hospital": "hospital doctor nurse ambulance", "garden": "garden backyard yard flowerbed", "bus": "passenger passengers", "roof": "roof rooftop chimney",
         "hallway": "hallway doormat doorbell"}
# What a thing can put on. From then on it wears it in every picture.
WEARS = {"mustache": r"mo?ustache", "hat": r"hat\b", "glasses": r"glasses", "crown": r"crown", "tie": r"\b(bow ?)?tie\b", "scarf": r"scarf"}
NIGHT, DAY = r"\b((good|to|mid)?night|dark|asleep|a\.?m\.?)\b|in the morning", r"\b(sunrise|daylight|noon|lunch|(next|every|good) (day|morning)|breakfast)\b"
# Who speaks how: a voice, and how much higher or lower than usual.
VOICES = {"you": ("puck", 1.0), "mom": ("bella", 1.0), "dad": ("michael", 1.0), "grandma": ("emma", 0.95), "kid": ("sarah", 1.22),
          "friend": ("eric", 1.0), "boss": ("onyx", 1.0), "thing": ("lily", 1.25)}
# What is heard when something happens.
SOUNDS = {"falls": "thud", "flies in": "whoosh", "grows": "pop", "shrinks": "stop", "shakes": "shake", "spins": "spin", "floats away": "swim",
          "chases": "whoosh", "hits": "thud", "melts": "stop", "hides": "pop", "multiplies": "pop", "explodes": "boom", "burns": "whoosh",
          "stinks": "creak", "splashes": "swim", "jumps": "pop", "runs": "whoosh", "breaks": "snap", "glows": "ding",
          "climbs on": "pop", "opens the door": "creak", "knocks at the door": "thud", "grabs": "snap", "hides behind": "pop", "follows": "shake",
          "sits in your chair": "creak", "waves": "ding"}
ACT_SOUNDS = {"falls": "thud", "runs": "whoosh", "jumps": "pop", "throws": "whoosh", "panics": "shake", "cheers": "ding", "hides": "creak",
              "pushes": "creak", "pulls": "creak", "locks the door": "snap", "knocks": "thud", "gives": "ding", "climbs": "creak", "digs": "shake",
              "sits down": "pop"}

ROLE = "You make short funny cartoons that people watch to the end. You do each task by filling in a form."

STORY = """You write a short cartoon, one line at a time. A voice says the lines, and every line gets its own moving picture.
One thing makes trouble for "you", because it WANTS something. You try to stop it, and it gets around every try.
- Everything happens BECAUSE of the line before. No new creature, person or thing joins in without a reason.
- Every line is something that a camera can film: somebody does something, or something moves, breaks or grows.
- 4 to 12 short spoken words. Tell it to "you", as if it happens right now. Never explain a feeling.
- Cartoon things may do what people do: ring a doorbell, wear a hat, call your mom."""
# One worked example: the idea, the trouble, what it wants, line 1, and every other line with the reason why it follows.
TOLD = ("you forgot to feed the cat", "cat", "its dinner", "You forgot to feed the cat.", [
    ("It is hungry, so it wakes you up.", "It sits on your face. At three in the morning."),
    ("It sits on your face, so you cover your face.", "You hide under the blanket."),
    ("You are under the blanket, so it gets under there first.", "The cat is already in there."),
    ("The blanket did not help, so you put a door between you.", "So you lock it out of the bedroom."),
    ("It is outside now, so it uses the doorbell.", "It rings the doorbell. All night."),
    ("It wants its dinner and you forgot.", "You had one job."),
    ("It wants dinner, so you look for cat food.", "You run for the cat food. The bag is empty."),
    ("There is no food, so it waits at the table.", "So it sits down at the table. With a knife and a fork."),
    ("The only food left is yours.", "You give it your own dinner."),
    ("It has the dinner now, but cats are picky.", "It sniffs once. And it walks away."),
    ("It began with a hungry cat. Now you are the hungry one.", "Now you are hungry. And you sit on its face.")])
TRY = 'Begin with "You" or "So you".'
# What each line after the first is for. The third and fourth are left out of a short cartoon.
BEATS = ["The first thing the {trouble} does to get {wants}. You notice it.",
         f"You do something simple and sensible against that. {TRY}",
         "How the {trouble} gets around exactly what you just did. Use the same place or object again.",
         f"You try something bigger. {TRY}",
         "How the {trouble} gets around exactly that too. Sillier than before: it does what a person would do.",
         "What the {trouble} says to you now, out loud, in at most 8 words. It is about {wants}.",
         f"Your last, desperate try to get rid of it. The biggest one. You do not give in yet. {TRY}",
         "The craziest thing of all: what comes out of exactly that last try. It is far too big, too many or too much.",
         'You give the {trouble} what it wants: {wants}. Begin with "Fine." or "So you".',
         "The {trouble} has {wants} now. It behaves as if that was always so, and there is no room left for you.",
         'The very last line turns the beginning around. It began with: "{first}" Now the same thing happens to you. Begin with "Now you".']
SPEAKS = 5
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

# What some choices look like. The stage has only one picture for each.
MEANS = {"car": "sitting in it", "bus": "sitting in it", "sea": "under water", "hallway": "at the front door", "hides": "behind a box", "pulls": "with a rope", "climbs": "a ladder",
         "calls": "on the phone", "is stuck": "in a basket", "falls": "from above", "chases": "the person", "hits": "the person", "swallows": "what lies there",
         "climbs on": "your head, or another thing", "hides behind": "your back"}


def explained(choices, leave=()):
    return ", ".join(f"{c} ({MEANS[c]})" if c in MEANS and c not in leave else c for c in choices)


DIRECT = f"""You are the director of a cartoon. For one line at a time you choose what is seen. People who cannot hear the voice must understand the \
story from your pictures alone. So the picture shows exactly what the line says: the one who acts in the line acts in the picture, and does that same thing.
- "a_picture": in one short sentence, who does what in this line, and with what. Nothing from other lines.
- "b_place": where it happens: {explained(PLACES)}. Stay where the story is, until it goes somewhere else. "nowhere" is a bright background for a thought.
- "c_night": true if it is dark.
- "d_who": the person in the picture: {", ".join(PEOPLE)}. "you" is the hero. "nobody" if the thing does it alone.
- "e_does": what that person does: {explained(ACTS, ["falls"])}. "holds", "eats", "throws" and "hugs" are done with the thing. If the thing acts in this line, \
the person only reacts to it.
- "f_feels": their face: {", ".join(FEELINGS)}. How would you feel if this happened to you?
- "g_thing": the thing that the line is about, or "nothing".
- "h_thing_does": what the thing does: {explained(MOVES, ["hides"])}. If the person acts in this line, the thing reacts, or it "sits".
- "i_thing_feels": its face, if it is alive.
- "j_size": how big the thing is: {", ".join(SIZES)}.
- "k_camera": "close on face" for a feeling, "close on thing" to look at it, "shake" for a shock, "zoom out" to show how many or how big, \
"zoom in" for a surprise, otherwise "push in".
- "l_word": the one word of the line at which it happens, copied from the line.
- "m_shout": a sound or a shout in big letters over the picture, such as "CRASH!" or "NO!", at most 8 letters. Usually empty.
Some of it is clear from the line already. Then you are told, and you choose the rest so that it fits."""
# Lines from another cartoon, directed: the thing acts, you act with a thing, you act alone, it speaks, and a line without an action.
SHOWN = [("The cat jumps on your bed and stares at you.", "The cat jumps onto the bed, and you jump up.", "bedroom", True, "you", "jumps", "surprised", "cat",
          "jumps", "angry", "big", "zoom in", "jumps", ""),
         ("So you give it a whole fish.", "You hold out a fish.", "kitchen", False, "you", "holds", "proud", "fish", "sits", "calm", "big", "push in", "fish", ""),
         ("The cat pushes your cup off the table.", "The cup breaks on the floor.", "kitchen", False, "nobody", "stands", "calm", "cup", "breaks", "calm", "big",
          "close on thing", "cup", "CRASH!"),
         ("So you run outside in your socks.", "You run, and the cat looks after you.", "street", False, "you", "runs", "scared", "cat", "sits", "happy", "small",
          "zoom out", "run", ""),
         ("I want a bigger bowl.", "The cat talks to you, and you feel guilty.", "street", False, "you", "stands", "embarrassed", "cat", "talks", "angry", "big",
          "push in", "bigger", "")]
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


def shot_form(things, left={}):
    """What can be chosen for one picture. `left` holds the choices that the line leaves open; what it leaves no choice about is not asked."""
    fields = {"a_picture": str, "b_place": PLACES, "c_night": bool, "d_who": PEOPLE, "e_does": ACTS, "f_feels": FEELINGS, "g_thing": [*things, "nothing"],
              "h_thing_does": MOVES, "i_thing_feels": FEELINGS, "j_size": SIZES, "k_camera": CAMERAS, "l_word": str, "m_shout": str}
    return form(**{k: left.get(k, v) for k, v in fields.items() if len(left.get(k, "ab")) > 1})


def place_of(line):
    """The place that a line names, or "". Something "as big as a car" is not in a car."""
    said = set(shorts.bare(re.sub(r"\b(as|like) an? \w+", "", line)).split())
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


# When a line says how something moves, that is what must be seen. In the order of how much there is to see.
AT_YOU = r"\w*\b[^.!?]{0,40}\b(you|your (head|face|nose|cheek|leg|foot|toe|hand|arm|finger|ear|back|butt|belly)s?)\b"
MOVING = {"climbs on": r"\b(climb|jump|sit|hop|crawl|sleep|lie)s?\b[^.!?]{0,20}\b(on|onto|on top of) (you\b|your (head|face|shoulder|back|lap|belly|chest))|asleep on (top of )?you\b|\bcovers? you\b",
          "sits in your chair": r"\bsits? [^.!?]{0,15}\b(chair|sofa|couch|table|seat|desk)\b", "hides behind": r"\b(hides?|sneaks?|sneaking)\b[^.!?]{0,8} behind\b",
          "knocks at the door": r"\bknocks?\b(?! (over|down|the|your|you))|\brings?\b.*\bbell\b", "opens the door": r"\b(open|kick|push|break|unlock)s?\b[^.!?]{0,15}\bdoor\b|\b(comes?|walks?) (in|back|home)\b|\benters\b",
          "swallows": r"\b(swallow|gobble|devour|eat)s?\b|drinks", "explodes": r"explod|bursts?\b", "multiplies": r"multipl|\bcop(y|ies)\b|\btwins\b",
          "hits": rf"\b(punch|kick|slap|hit|smack|bit|bump|attack|shoot|poke|push)(?!chair){AT_YOU}", "grows": r"\bgr(o|e)w|swell|inflat|puffs up|gets? (big|huge|giant)",
          "shrinks": r"shrink|gets? (small|tiny)", "melts": r"\bmelt", "breaks": r"\b(breaks?|cracks?)\b(?! (the|a|an|your|into|out))|shatter",
          "splashes": r"\b(spray|splash|squirt|sprinkle|leak|drip|pour|spit|water)s\b", "burns": r"\bburns\b|\bfire\b", "chases": r"\bchases?\b", "follows": r"\bfollows?\b",
          "jumps": r"\b(jump|hop|leap|climb|bounce)s?\b", "flies in": r"\bfl(y|ies)\b", "falls": r"\bfalls?\b(?! asleep)|drops? |\bcollapse|\blands\b",
          "grabs": r"\b(grab|steal|snatche|take|catche|pull|hold)s\b", "waves": r"\bwaves?\b|\bsays? (hi|hello|goodbye|bye)\b",
          "runs": r"\b(run|drive|roll|race|crawl|walk|march|slide|rushe|leave)s?\b|escap", "spins": r"\b(spin|dance|twirl)", "shakes": r"shiver|trembl|shak|laugh|giggl|sneez|snor|wiggl|cries|sobs",
          "hides": r"\bhid(es?|ing)\b|sneak", "floats away": r"\bfloat|drifts", "stinks": r"\bst(ink|ank)|\bsmell|\bburp|\bfart|\brot(s|ten)?\b", "glows": r"\bglow|\bshin(es?|ing)\b",
          "talks": r"\b(say|scream|shout|whisper|sing|yell|ask|tell|complain)s\b", "sits": r"\b(sit|sleep|lie|wait|stare|look|watche|stay|hang)s\b|asleep"}
# What a thing only does when the line says so: it changes the story. The rest may be its answer to what you do.
QUIET = ["sits", "shakes", "jumps", "hides", "talks"]
CLOSE = ("close on face", "close on thing")
FAR = {"runs", "chases", "follows", "flies in", "floats away", "throws"}  # Whoever does this would leave a narrow picture.


# The same for people. What they do with a thing comes first, then what they do alone.
DOING = {"is stuck": r"^\W*now you\b.*\b(in|inside|into) (the|a|an|its|your|my)\b.*\b(basket|box|jar|bag|drawer|machine|carton|fridge|cage|bowl|closet|bin|can)\b",
         "hugs": r"\b(hug|cuddle|kiss)s? (it|the|your|him|her)\b|(give|here is|gets?).{0,20}\bhug\b", "throws": r"\b(throw|toss)s?\b|\bflings?\b", "eats": r"\b(eat|drink|swallow|bite)s?\b",
         "gives": r"\b(give|bring|offer|show|hand|buy|feed|serve|pour)s?\b",
         "holds": r"\b(grab|hold|pick up|carry|carries|take|put|tie|wrap|lift|wash)s?\b|\bhides?(?= (it|them|the|your)\b)", "sleeps": r"\b(sleep|fall asleep|lie down|nap)s?\b",
         "hides": r"\bhides?\b(?! (it|them|the|your)\b)", "runs": r"\b(run|rushe?|escape|flee)s?\b", "falls": r"\b(fall|trip|slip|faint)s?\b(?! asleep)", "jumps": r"\b(jump|hop)s?\b", "pushes": r"\b(push|shove|kick)(es|s)?\b",
         "pulls": r"\b(pull|drag|tug)s?\b", "locks the door": r"\block(s|ed)?\b|\b(close|shut|slam)s? the door\b", "knocks": r"\bknocks?\b", "climbs": r"\bclimbs?\b", "digs": r"\b(dig|burie|bury)s?\b",
         "calls": r"\b(call|phone)s?\b", "laughs": r"\b(laugh|giggle)s?\b", "sits down": r"\bsits?\b",
         "cheers": r"\b(cheer|celebrate|clap|dance|sing)s?\b", "cries": r"\b(cry|cries)\b", "panics": r"\b(panic|scream)s?\b", "points": r"\b(point|tell|yell|shout|say|order)s?\b",
         "looks closely": r"\b(look|stare|check|search|find|see|open)s?\b", "thinks": r"\b(think|wonder|decide)s?\b", "walks": r"\b(walk|go|leave|follow|drive)s?\b"}
WITH = ("holds", "eats", "throws", "hugs")
# How somebody takes what a thing does. With both hands full they could not, and then the stage would leave out what the thing does.
ANSWERS = ["stands", "runs", "jumps", "falls", "points", "shakes", "cheers", "cries", "thinks", "panics", "laughs"]
ALONE = [*ANSWERS, "looks closely", "walks", "hides", "sits down", "calls"]
BUSY = ("pushes", "pulls", "locks the door", "knocks", "climbs", "digs", "sleeps", "hides")
START = r"(?:(?:so|then|now|and|but|fine|okay|suddenly|finally|at first|at last),? |\W)*"
NO = r"\b(not|never|no|nothing|forgot|forget|cannot)\b|n't\b"


def said(looks, words):
    """Which of these the words say, the clearest first."""
    return [name for name, look in looks.items() if re.search(look, words, re.I)]


def person_of(line):
    """The person a line begins with: whoever that is acts in it."""
    found = re.match(rf"{START}(?:your |the )?({'|'.join(PEOPLE[:-1])})\b|{START}here is\b", line, re.I)
    return (found[1] or "you").lower() if found else ""


def doing(line):
    """What a person does, if the line begins with one and says so."""
    return next(iter(said(DOING, line)), "") if person_of(line) and not re.search(NO, line, re.I) else ""


def moves(line, name):
    """Everything the thing does in this line, if it begins with the thing."""
    about = re.match(rf"{START}(?:(?:the|your|an?|this) )?(?:(?:tiny|little|big|giant|huge|old|whole) )*(?:{re.escape(name)}|it|they)\b(.*)", line, re.I | re.S) if name else None
    return [move for move in said(MOVING, about[1]) if move in MOVES] if about and not re.search(NO, about[1].split(" and ")[0], re.I) else []


def moving(line, name):
    """What there is to see of it."""
    return next(iter(moves(line, name)), "")


def taken(line, act, cast, trouble, last):
    """The thing that a person holds, eats, throws or hugs: "a pillow" in "you throw a pillow at the sock"."""
    verb = re.search(DOING[act], line, re.I)
    after = line[verb.end():] if verb and act != "hugs" else line
    named = sorted((m.start(), -len(name), name) for name in cast if (m := re.search(rf"\b{re.escape(name)}(e?s)?\b", after, re.I)))
    if act == "hugs" or re.match(r"\W*(it|them|him|her)\b", after, re.I):
        return trouble if trouble in cast else last if last in cast else named[0][2] if named else ""
    return named[0][2] if named else ""


def at_word(look, line):
    """The word at which it happens: "throw" in "So you throw a pillow"."""
    found = re.search(look, line, re.I)
    return (shorts.bare(found[0]).split() or [""])[0] if found else ""


def size_of(name, line, sizes):
    """How big a thing is by now, or "" if it was not seen yet. It only changes when a line says so."""
    for size, look in (("giant", "giant|huge|enormous"), ("small", "tiny|small|little")):
        if name and re.search(rf"\b({look}) (\w+ )?{re.escape(name)}\b|\b(is|are|gets?|becomes?|turns?|grows?)( \w+)? ({look})\b(?! \w)", line, re.I):
            return size
    return sizes.get(name, "")


def open_to(line, cast, before, trouble=""):
    """What is left to choose for this line: {field: choices}. Who acts comes first, then what they do, then with what. What the line says is settled,
    and what would tell another story is not on the list. The rest is free."""
    say, left, last = line["say"], {}, before["thing"] if before else ""
    person, act, thing, hits = person_of(say), doing(say), "", []
    if line["who"] in cast:  # It speaks.
        thing = line["who"]
        left = {"h_thing_does": ["talks", "jumps", "shakes", "waves"], "e_does": ANSWERS}
    elif line["who"] in PEOPLE[:-1]:
        left = {"d_who": [line["who"]], "e_does": ALONE}
    elif person:
        if act == "gives":  # "You give it a cake": it is seen, and the cake comes along as the second thing.
            to = [name for name in (trouble, last) if name in cast and cast[name].get("alive") and re.search(rf"\b(it|them|him|her|{re.escape(name)})\b", say, re.I)]
            thing = to[0] if to else taken(say, act, cast, trouble, last)
        elif act in WITH:
            thing = taken(say, act, cast, trouble, last)
        # What is held cannot always be drawn. Then at least who does something is seen.
        left = {"d_who": [person], "e_does": [act] if act and (thing or act not in WITH) else ["stands", "points", "walks", "looks closely"] if act else ALONE}
        thing = thing or meant(say, "", cast, last, trouble) or (trouble if act == "is stuck" and trouble in cast else "")
        if thing and (left["e_does"][0] in (*WITH, "gives", "is stuck") or not cast[thing].get("alive")):
            left["h_thing_does"] = ["sits"]
        else:  # What you do to it, it does: you dance with it.
            left["h_thing_does"] = ["sits", "shakes", "talks"] if act in BUSY else [*QUIET, *(m for m in said(MOVING, say) if m in ("spins", "falls", "runs"))]
    else:
        thing = meant(say, "", cast, last, trouble)
        hits = moves(say, thing)[:2]
        left = {"e_does": {"chases": ["runs"], "follows": ["walks"]}.get("".join(hits[:1]), ANSWERS), "h_thing_does": hits or MOVES}
        if re.search(r"\bhugs you\b", say, re.I):  # Arms are needed for it, and only people have them.
            left.update(e_does=["hugs"], h_thing_does=["sits"])
        if hits[:1] == ["sits"] and re.search(r"\b(sleep|lie)s? (in|on) your bed\b", say, re.I):
            left["e_does"] = ["sleeps"]  # That is how the stage shows a bed with both in it.
        if re.search(r"\byour?\b", say, re.I) or {"chases", "follows"} & set(hits):
            left["d_who"] = ["you"]
    if thing:
        left["g_thing"] = [thing]
        if not cast[thing].get("alive"):
            left["i_thing_feels"] = ["calm"]
        if size := size_of(thing, say, before["sizes"] if before else {}):
            left["j_size"] = [size]
        elif not before or thing == trouble:
            left["j_size"] = ["big"]  # Whoever makes the trouble has to be seen well, and needs something to grow into.
    if len(left["e_does"]) == 1 and act != "is stuck" or hits:
        left["l_word"] = [at_word(r"\bhug\w*" if act == "hugs" else DOING[act] if act else MOVING[hits[0]] if hits else "", say)]
    if before:  # The story stays where it is until a line says something else. Otherwise nobody understands where we are.
        left["b_place"] = [line["who"] not in cast and place_of(say) or before["place"]]
        left["c_night"] = [bool(re.search(NIGHT, say, re.I)) or before["night"] and not re.search(DAY, say, re.I)]
        whole = before["camera"] in CLOSE or before.get("near") or hits or act in (*WITH, *BUSY, "gives", "is stuck")  # Both have to be seen.
        left["k_camera"] = [c for c in CAMERAS if c != before["camera"] and not (whole and c in CLOSE or c == "close on face" and line["who"] in cast or c == "zoom in" and {*hits, *left["e_does"][:1]} & FAR)]
        for field, seen in (("e_does", before["does"]), ("h_thing_does", before["thing_does"])):  # Only a mere reaction must differ from the last one.
            if len(left.get(field, ())) > 3 and seen not in ("stands", "sits"):
                left[field] = [c for c in left[field] if c != seen]
        if before.get("shout"):
            left["m_shout"] = [""]  # Big letters over every picture are only noise.
    elif place_of(say):
        left["b_place"] = [place_of(say)]
    else:
        left["b_place"] = [place for place in PLACES if place != "nowhere"]  # The story stays there, so it has to be a real place.
    return left


def put_on(line):
    """What the thing puts on in this line."""
    if not re.search(r"\b(wear|puts? on|dress|with an?|in an?)", line, re.I) or re.search(r"\byou (wear|put)", line, re.I):
        return []
    return [name for name, look in WEARS.items() if re.search(look, line, re.I)]


NICKNAME = r"\byou (little|big|silly|stupid|old|tiny|dirty|smelly)\b.*"


def meant(say, chosen, cast, last, trouble=""):
    """The thing that a line is about, or what was chosen if the line does not say. A small model keeps showing the first one, also when the milk has
    become a puddle."""
    if trouble in cast and re.search(NICKNAME, say, re.I):
        return trouble  # "You little monster" is no monster, but the sock that is talked to.
    if re.match(r"((then|and|now|so|but|suddenly|at first),? )*it\b", say.lower()):  # "It chases you" is whatever was there just now.
        return last if last in cast and cast[last].get("alive") or trouble not in cast and last in cast else trouble if trouble in cast else chosen
    spoken = {word.rstrip("s") for word in shorts.bare(say).split()}
    heard = {name: sum(word.rstrip("s") in spoken for word in name.split()) for name in cast}
    if heard.get(trouble):
        return trouble  # "The milk pulls the seatbelt through the steering wheel" is about the milk.
    best = max(heard.values(), default=0)
    if best and not (chosen and heard[chosen] == best):
        return next(name for name in cast if heard[name] == best)
    return chosen or (trouble if trouble in cast and re.search(r"\b(it|its|them)\b", say, re.I) else "")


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
    if count > 15:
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
    """Whether a line, or a sentence in it, is mostly one of the others."""
    for part in [say, *re.split(r"[.!?]+", say)]:
        said = set(shorts.bare(part).split())
        if len(said) > 2 and any(len(said & set(shorts.bare(other).split())) >= 0.75 * len(said) for other in others):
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

    book, drawn, ending, kept_wishes, trouble, wants = None, None, ENDING, "", "", ""

    # 1. The story

    def story(self, idea, seconds):
        """Line by line: the one thing that makes trouble, what it wants, and what follows from what."""
        self.box.tell("1. Making up the story.")
        old, trouble, wants, first, rest = TOLD
        shown = "\n".join(f"{n}. (because: {why}) {say}" for n, (why, say) in enumerate(rest, 2))
        # What stays the same goes into the role, so that the model has to read it only once.
        role = (f"{ROLE}\n\n{STORY}{self.kept_wishes}\n\nAn example. Idea: {old}\nThe trouble: {trouble}. It wants: {wants}.\n1. {first}\n{shown}\n\n"
                "That example is used up: never take its lines or its jokes. Now a new cartoon.")
        used = [first, *(say for _, say in rest)]
        plan, fault = {}, ""
        offered = random.Random(idea).sample(WANTS, 6)  # Another idea gets other wishes to choose from, so that the films differ.
        for go in range(TRIES):
            self._go_on()
            plan = self.ask(role, f"Idea: {idea}\nFill in:\n- \"a_first\": line 1, the idea itself happening to \"you\". Begin with You or Your, at most 9 words.\n"
                                  "- \"b_trouble\": the one thing that makes the trouble. One or two plain words from the idea.\n- \"c_wants\": what it wants from you. Choose "
                                  f"the funniest that fits: {'; '.join(offered)}.{fault}", form(a_first=str, b_trouble=str, c_wants=offered), steady=False)
            known = {one(w) for w in shorts.bare(f"{idea} {plan['a_first']}").split()}
            if fault := line_fault(plan["a_first"], True):
                fault = f"\nYour last line 1 was \"{plan['a_first']}\". {fault}"
            elif not known & {one(w) for w in shorts.bare(plan["b_trouble"]).split() if w not in COMMON}:
                fault = f"\nThere is no {plan['b_trouble']} in the idea. The trouble is a thing that the idea names, even if it is not alive: it comes to life."
            else:
                break
        trouble, wants = re.sub(r"^(the|a|an|your|my) ", "", plan["b_trouble"].strip(" .").lower()) or "it", plan["c_wants"].strip(" .")
        self.trouble, self.wants = trouble, wants
        lines = [{"say": " ".join(plan["a_first"].split()).strip('"'), "who": "narrator"}]
        beats = [(n, beat) for n, beat in enumerate(BEATS) if seconds >= 30 or n not in (3, 4)]
        for number, beat in beats:
            self.box.tell(f"1. Writing line {len(lines) + 1} of {len(beats) + 1}.")
            say, why = self.next_line(role, idea, trouble, wants, [l["say"] for l in lines], beat, used, number == SPEAKS)
            if say:
                lines.append({"say": say, "who": trouble if number == SPEAKS else "narrator", "why": why})
        if len(lines) < 6:
            raise shorts.ShortError("The story did not work out. Try again, or describe the idea in more words.")
        return self.proofread(lines)

    def proofread(self, lines):
        """Slips of grammar are heard at once when a voice reads them. Only small corrections count, so that the story stays the same."""
        told = "\n".join(f"{n}. {line['say']}" for n, line in enumerate(lines, 1))
        made = self.ask("You correct the grammar and spelling of short lines. You change as few words as you can, and you copy a line that is correct already.",
                        f"{told}\n\nFill in every line, corrected, without its number. \"line_01\" is line 1, and so on.",
                        form(**{f"line_{n:02}": str for n in range(1, len(lines) + 1)}))
        corrected = []
        for n, line in enumerate(lines, 1):
            say = re.sub(r"^\d+\. *", "", " ".join(made[f"line_{n:02}"].split()).strip('"'))
            near = difflib.SequenceMatcher(None, shorts.bare(line["say"]).split(), shorts.bare(say).split()).ratio()
            corrected.append({**line, "say": say} if near >= 0.7 and not line_fault(say, n == 1) else line)
        return corrected

    def next_line(self, role, idea, trouble, wants, before, beat, used, speaks=False):
        """The next line, with the reason for it first: a small model that has to say why does not jump to something else."""
        told, fault, best = "\n".join(f"{n}. {say}" for n, say in enumerate(before, 1)), "", ""
        task, worn = beat.format(trouble=trouble, wants=wants, first=before[0]), worn_out(before, f"{trouble} {wants}")
        if worn:
            task += f" Worn out, so do not use these words again: {', '.join(worn)}."
        for go in range(TRIES):
            self._go_on()
            made = self.ask(role, f"Idea: {idea}\nThe trouble: {trouble}. It wants: {wants}.\n{told}\n\nNow line {len(before) + 1}. {task}\n- \"a_because\": in at most 12 "
                                  f"words, why this comes from line {len(before)}: \"{before[-1]}\"\n- \"b_say\": the line itself.{fault}",
                            form(a_because=str, b_say=str), steady=False)
            say = re.sub(r"^[\w ]{2,20}:\s+", "", " ".join(made["b_say"].split())).strip('"')
            wrong = (line_fault(say, False, before) or (copied(say, used) and "That is taken from the example. Make up your own.")
                     or (not speaks and re.search(r"\b(I|I'm|I'll|my|me)\b", say) and f'This line is told to "you". Call the {trouble} "it", not "I".')
                     or (len(again := [w for w in worn if re.search(rf"\b{re.escape(w)}s?\b", say, re.I)]) > 0 and f"Do not use {', '.join(again)} again. Let something else happen.")
                     or (copied(say, before) and "That is almost the same as a line before. Something new has to happen."))
            if not wrong:
                return say, made["a_because"]
            best = best or (say if re.search(r"\w", say) and len(say.split()) <= 15 and not copied(say, [*used, *before]) else "")
            fault = f"\nYour last try was \"{say}\". {wrong}"
        return best, ""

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
        shots, wearing = [], []
        examples = "\n\n".join(f"Line: {row[0]}\n" + json.dumps(dict(zip(shot_form(cast)["required"], row[1:]))) for row in SHOWN)
        story = "\n".join(f"{n}. {l['who']}: {l['say']}" for n, l in enumerate(lines, 1))
        things = "\n".join(f"- {name}" + (" (alive)" if thing["alive"] else "") for name, thing in cast.items())
        role = f"{ROLE}\n\n{DIRECT}\n\nExamples from another cartoon:\n\n{examples}\n\nNow this cartoon. All its lines:\n{story}\n\nThings that can be seen:\n{things}"
        for number, line in enumerate(lines, 1):
            self._go_on()
            self.box.tell(f"4. Directing line {number} of {len(lines)}.")
            before = shots[-1] if shots else None
            if before and re.search(r"\bleft\b.*\ball night", lines[number - 2]["say"], re.I):
                before = {**before, "night": False}  # What was out all night is found in the morning.
            left = open_to(line, cast, before, self.trouble)
            clear = {field: choices[0] for field, choices in left.items() if len(choices) == 1}
            few = "".join(f"\n{field} is one of: {', '.join(choices)}." for field, choices in sorted(left.items()) if len(choices) > 1)
            earlier = "The picture just before: " + ", ".join(f"{before[who]} {before[does]}" for who, does in (("who", "does"), ("thing", "thing_does")) if before[who]) + "." if before else "It is the first picture, so it must be a shock."
            speaks = f"\n{line['who']} says this line." if line["who"] != "narrator" else ""
            made = self.ask(role, f"{earlier}\n\nLine {number}: {line['say']}{speaks}\nClear already: {json.dumps(dict(sorted(clear.items())))}{few}", shot_form(cast, left))
            shot = self.shot({**made, **clear}, line, cast, before)
            wearing = list(dict.fromkeys([*wearing, *put_on(line["say"])]))
            shots.append({**shot, "wears": wearing if shot["thing"] == self.trouble else []})
        return shots

    def shot(self, made, line, cast, before):
        """A choice that was made, as the stage wants it, and put right where it cannot be drawn."""
        say, left = line["say"], open_to(line, cast, before, self.trouble)
        made = {field: value if value in left.get(field, [value]) else left[field][0] for field, value in made.items()}
        thing = made["g_thing"] if made["g_thing"] in cast else ""
        if thing and not cast[thing]["alive"] and person_of(say):
            made["h_thing_does"] = "sits"  # Bread does not jump by itself.
        spoken = shorts.bare(say).split()
        shout = re.sub(r"[^\w !?']", "", made["m_shout"]).strip().upper()
        shot = {"place": made["b_place"], "night": made["c_night"], "who": made["d_who"], "does": made["e_does"], "feels": made["f_feels"],
                "thing": thing, "thing_does": made["h_thing_does"], "thing_feels": made["i_thing_feels"], "size": made["j_size"], "camera": made["k_camera"],
                "when": next((w for w in shorts.bare(made["l_word"]).split() if w in spoken), ""),
                "shout": shout if len(shout) <= 10 and shorts.bare(shout) not in ("empty", "none") else "", "alive": bool(thing) and cast[thing]["alive"],
                "speaker": "thing" if line["who"] in cast else line["who"]}
        if thing and moving(say, thing) and (word := at_word(MOVING.get(shot["thing_does"], "$"), say)):
            shot["when"] = word
        # "The sock uses the book as a ramp" needs both, and so does "You throw a pillow at it".
        shot["also"] = next((name for name in cast if name not in (thing, self.trouble) and not cast[name]["alive"]
                             and re.search(rf"\b{re.escape(name)}\b", re.sub(NICKNAME, "", say, flags=re.I), re.I)), "")
        if thing != self.trouble and self.trouble in cast and shot["does"] in WITH and re.search(rf"\b(it|{re.escape(self.trouble)})\b", say, re.I):
            shot["also"] = self.trouble
        sizes = before["sizes"] if before else {}
        if thing:
            shot["size"] = size_of(thing, say, sizes) or shot["size"]
            step = {"grows": 1, "shrinks": -1}.get(shot["thing_does"], 0)
            shot["sizes"] = {**sizes, thing: SIZES[max(0, min(len(SIZES) - 1, SIZES.index(shot["size"]) + step))]}
        else:
            shot.update(sizes=sizes, thing_does="sits")
        if shot["does"] in WITH:  # It has to fit into two arms, and both have to be seen.
            shot.update(thing_does="sits", size="big" if shot["size"] == "giant" else shot["size"], camera="zoom in" if shot["camera"] in CLOSE else shot["camera"])
        if shot["does"] == "is stuck":  # The end of many stories: you sit where the thing was, and it looks at you.
            shot.update(thing_does="sits", size="big", camera="zoom out", feels="embarrassed", thing_feels="happy", also="")
        if shot["does"] == "hugs" and person_of(say):
            shot.update(feels="happy", thing_feels="happy")
        for heard, feels in ((r"laugh|smil|giggl|grin", "happy"), (r"angr|furious|growl", "angry"), (r"\bcr(y|ies|ied)\b|\bsad", "sad")):
            if re.search(heard, say.lower()) and not re.search(r"\byou (laugh|smil|cry)", say.lower()):
                shot["thing_feels"] = feels
        if not thing and shot["who"] == "nobody":
            shot["who"] = "you"
        if not thing and (shot["does"] in WITH or shot["camera"] == "close on thing"):
            shot["does"], shot["camera"] = "looks closely" if shot["does"] in WITH else shot["does"], "zoom in"
        if shot["who"] == "nobody" and shot["camera"] == "close on face":
            shot["camera"] = "close on thing"
        if shot["thing_does"] == "hits" and shot["who"] != "nobody":
            shot.update(camera="shake", size="big")  # Who is hit has to be seen as well.
        if set(shorts.bare(shot["also"]).split()) & set(HINTS.get(shot["place"], "").split()):
            shot["also"] = ""  # The place shows it already.
        shot["near"] = bool(before) and before["camera"] in CLOSE  # After a close picture come two that show the whole place.
        if before and shot["camera"] == before["camera"]:
            shot["camera"] = next(c for c in ("push in", "zoom in", "zoom out") if c != before["camera"])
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
