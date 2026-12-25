"""Free artwork for the video maker: the emoji that Google drew, most of them animated.

A line of a script gets a place, a motion and up to three things, and scene_worker.py
draws them. The artwork is kept in Spedicus's data folder, so it is fetched once.
"""
import re
import unicodedata

from . import web

MOVING = "https://fonts.gstatic.com/s/e/notoemoji/latest/{}/"
STILL = "https://raw.githubusercontent.com/googlefonts/noto-emoji/v2.047/"
# Drawings made of shapes (json, svg) stay sharp at any size. These few come out wrong that way: they
# lose a part, or their glass and wings turn dark.
DOTTED = "🪤🌝🌚🥂💞⌛⏳🪰💥"
CREDIT = ("Noto Emoji by Google, CC BY 4.0 (animated) and Apache 2.0 (still), "
          "https://googlefonts.github.io/noto-emoji-animation/")
PLACES = ["ocean", "body", "space", "sky", "nature", "night", "fire", "ice", "desert", "city", "plain"]
MOTIONS = ["fall", "zoom", "shake", "spin", "pop"]
# Some things have a place and a movement of their own, whatever the model says.
BEATING, SWIMMING = "🫀❤💓", "🐙🦑🐠🐟🐡🦈🐬🐳🐋🪼🦭🐢"
HOMES = {
    "ocean": SWIMMING + "🦞🦀🦐🪸🐚🤿🌊", "body": BEATING + "🫁🧠🩸🦴🦠🧬", "fire": "🔥🌋", "desert": "🐪🐫🌵🦂🏜",
    "space": "🚀🪐🌍🌎🌏🌑🌕🌙🛰☄🌌👽🛸🔭", "sky": "✈🚁🦅🕊🎈☁🌈🪂🦜", "ice": "🐧❄🧊⛄", "city": "🏙🏢🏛🗽🚗🚕🚌🚦",
    "nature": "🦩🐝🌳🌲🌴🌻🌱🦋🐻🦊🐺🐸🐿🦌🐛🐞🐜🍄🦉🐒🦍🐘🦁🐅🐇"}
STOPS = re.compile(r"\b(stop(s|ped|ping)?|inactive|paus(e|es|ed)|shuts? (down|off))\b", re.I)
DENIED = re.compile(r"\b(never|not|without|nor)\b|n't\b", re.I)
COUNTS = {"two": 2, "2": 2, "both": 2, "three": 3, "3": 3}
ANIMALS = (*range(0x1f400, 0x1f440), *range(0x1f980, 0x1f9af), 0x1fabc, 0x1fabf, 0x1face, 0x1facf)
BLUE_BLOOD = re.compile(r"\bblood\b[^.!?]*\bblue|\bblue(ish)?\b[^.!?]*\bblood\b", re.I)  # Octopuses, crabs and others.
PICTURE = "[\u203c-\u3299\U0001f000-\U0001faff]"
EMOJI = re.compile(f"{PICTURE}[\ufe0f\U0001f3fb-\U0001f3ff]*(?:\u200d{PICTURE}[\ufe0f\U0001f3fb-\U0001f3ff]*)*")

PLAN = {"type": "object", "required": ["lines"], "properties": {"lines": {"type": "array", "items": {
    "type": "object", "required": ["motion", "place", "things"], "properties": {
        "motion": {"type": "string", "enum": MOTIONS}, "place": {"type": "string", "enum": PLACES},
        "things": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3}}}}}}
DIRECTOR = """You plan the animation behind a short video. For each line of the script, show what it talks about:
- "things": 1 to 3 emoji for the things in that line, the most important first. Repeat one to show a number: three \
hearts are \U0001fac0\U0001fac0\U0001fac0. Show the animal, object or place itself. If a line says what an animal does, \
show that animal. No faces, hands, feet, arrows or symbols.
- "place": where it happens.
- "motion": "zoom" to go closer to one thing, "fall" for things that drop, "shake" for danger or force, "spin" for \
wheels and planets, "pop" for the rest.
Change the things from line to line, so that something new happens every few seconds."""


def by_name(words):
    """The emoji whose name fits the words best, such as an octopus for "octopus swimming"."""
    wanted = [w.upper() for w in re.findall(r"\w{3,}", words)]
    wanted += [w[:-1] for w in wanted if w.endswith("S")]
    best, most = "", 0
    for code in (*range(0x1f300, 0x1f650), *range(0x1f680, 0x1f700), *range(0x1f900, 0x1fb00), *range(0x2600, 0x27c0)):
        name = unicodedata.name(chr(code), "").split()
        score = sum(w in name for w in wanted) / (len(name) + 1)
        if score > most:
            best, most = chr(code), score
    return best


def subjects(topic):
    """The animals that a video is about, by their exact names."""
    known = {unicodedata.name(chr(code), "").lower(): chr(code) for code in ANIMALS}
    said = re.findall(r"\w+", topic.lower())
    return list(dict.fromkeys(known[n] for w in said for n in (w, w.removesuffix("s"), w.removesuffix("es")) if n in known))[:2]


def cast(things, say, animals):
    """Small models show any bird for a flamingo. So an animal that the line does not name gives way to the one it is about."""
    text = say.lower()
    named = [a for a in animals if unicodedata.name(a).lower() in text]
    if not (named or len(animals) == 1) or any(t[0] in animals for t in things):
        return things
    for n, thing in enumerate(things):
        if ord(thing[0]) in ANIMALS and unicodedata.name(thing[0]).lower() not in text:
            return things[:n] + [(named or animals)[0]] + things[n + 1:]
    return (named + things)[:3]


def counted(things, say):
    """As many as the line says, so "three hearts" shows three, with one other thing at most."""
    for number, noun in re.findall(r"\b(two|both|three|2|3)\s+(\w+)", say.lower()):
        for thing in things:
            if any(len(w) > 2 and noun.startswith(w) for w in unicodedata.name(thing[0], "").lower().split()):
                return [t for t in things if t != thing][:1] + [thing] * COUNTS[number]
    return things


def in_step(scene, spoken):
    """Let things appear, and hearts stop, when the voice says so. `spoken` is [(word, from, to)]."""
    end = spoken[-1][2]
    for number, thing in enumerate(scene["art"]):
        said = next((start for word, start, _ in spoken if any(
            re.sub(r"\W", "", word.lower()).startswith(name) for name in thing["name"].split() if len(name) > 2)), None)
        # The first one has popped up before the first frame, since the screen should never be empty.
        thing["from"] = -0.4 if not number else min((said or 0) + 0.15 * number, max(0, end - 0.9))
        if thing.pop("stops"):
            said = next((start for word, start, _ in spoken if STOPS.search(word)), end / 2)
            thing["stop"] = max(0.5, min(max(said, max(0, thing["from"]) + 0.9), end - 0.6))  # It beats once before it stops.


def have(folder, emoji):
    """The best file of this emoji that was fetched before, or None."""
    name = "_".join(f"{ord(c):x}" for c in emoji if c != "\ufe0f")
    kinds = ("json", "svg", "webp", "png") if emoji[0] not in DOTTED else ("webp", "png", "svg", "json")
    return next((file for kind in kinds if (file := folder / f"{name}.{kind}").is_file()), None)


def fetch(folder, emoji):
    """The file with this emoji, animated if possible, or None."""
    name = "_".join(f"{ord(c):x}" for c in emoji if c != "\ufe0f")
    shapes = emoji[0] not in DOTTED
    known = have(folder, emoji)
    if known and (not shapes or known.suffix in (".json", ".svg")):
        return known
    moving = [(MOVING.format(code) + file, kind) for file, kind in (("lottie.json", "json"), ("512.webp", "webp"))
              for code in (name, name + "_fe0f") if shapes or kind == "webp"]
    for address, kind in (*moving, (f"{STILL}svg/emoji_u{name}.svg", "svg"), (f"{STILL}png/512/emoji_u{name}.png", "png")):
        try:
            data = web.download(address, ("image/", "application/json", "text/plain"))
        except web.WebError:
            continue
        if not data:  # Google keeps an empty file for some that do not move.
            continue
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.{kind}").write_bytes(data)
        return folder / f"{name}.{kind}"
    return known


def still(folder, emoji, online):
    """The file with the drawing of this emoji that does not move, sharp at any size, or None."""
    name = "_".join(f"{ord(c):x}" for c in emoji if c != "\ufe0f")
    file = folder / f"{name}.svg"
    if not file.is_file() and online:
        data = None
        for place in (f"{STILL}svg/emoji_u{name}.svg", f"https://fonts.gstatic.com/s/e/notoemoji/latest/{name}/emoji.svg"):  # The second one if the first is busy.
            try:
                data = web.download(place, ("image/", "text/plain"))
                break
            except web.WebError:
                pass
        if not data:
            return None
        folder.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
    return file if file.is_file() else None


def plan(ask, lines, folder, online, topic=""):
    """[{place, art: [{file, name, motion, stops}]}] with one scene for each line."""
    listed = "\n".join(f"{n}. {l['say']}" for n, l in enumerate(lines, 1))
    made = ask(DIRECTOR, f"The {len(lines)} lines:\n{listed}\n\nPlan the {len(lines)} scenes in order.", PLAN, steady=False)["lines"]
    animals = subjects(topic)
    scenes, found, blue = [], {}, BLUE_BLOOD.search("\n".join(l["say"] + "." for l in lines))
    for number, line in enumerate(lines):
        scene = made[number] if number < len(made) else {"motion": "pop", "place": "plain", "things": []}
        things = [e for t in scene["things"] for e in EMOJI.findall(t)][:3] or [by_name(line["show"])]
        things = cast(list(filter(None, things)), line["say"], animals)
        for thing in things:
            if thing not in found:
                found[thing] = fetch(folder, thing) if online else have(folder, thing)
        things = counted([t for t in things if found.get(t)], line["say"])
        stop = STOPS.search(line["say"]) and not DENIED.search(line["say"])
        hearts = [n for n, t in enumerate(things) if t[0] in BEATING]
        # Of several hearts one stops, unless the line says that they all do.
        every = re.search(r"\b(all|both)\b|\bhearts (stop|pause|shut|become)\b", line["say"], re.I)
        stopping = (hearts if every else hearts[-1:]) if stop else []
        moves = [scene["motion"] if scene["motion"] == "zoom" and len(things) == 1 else
                 "beat" if t[0] in BEATING else "swim" if t[0] in SWIMMING else scene["motion"] for t in things]
        first = next((t for t in things if t in animals), things[0] if things else " ")
        home = next((place for place, those in HOMES.items() if first[0] in those), scene["place"])
        cold = bool(blue) and not re.search(r"\bred\b", line["say"], re.I)
        scenes.append({"place": home, "blue": cold and home == "body", "art": [
            {"file": str(found[t]), "name": unicodedata.name(t[0], "").lower(), "motion": move, "stops": n in stopping,
             "blue": cold and t[0] == "\U0001fa78"} for n, (t, move) in enumerate(zip(things, moves))]})
    return scenes
