"""Free artwork for the video maker: the emoji that Google drew, most of them animated.

A line of a script gets a place, a motion and up to three things, and scene_worker.py
draws them. The artwork is kept in Spedicus's data folder, so it is fetched once.
"""
import re
import unicodedata

from . import web

MOVING = "https://fonts.gstatic.com/s/e/notoemoji/latest/{}/512.webp"
STILL = "https://raw.githubusercontent.com/googlefonts/noto-emoji/v2.047/png/512/emoji_u{}.png"
CREDIT = ("Noto Emoji by Google, CC BY 4.0 (animated) and Apache 2.0 (still), "
          "https://googlefonts.github.io/noto-emoji-animation/")
PLACES = ["ocean", "body", "space", "sky", "nature", "night", "fire", "ice", "desert", "city", "plain"]
MOTIONS = ["fall", "zoom", "shake", "spin", "pop"]
# Some things have a place and a movement of their own, whatever the model says.
BEATING, SWIMMING = "🫀❤💓", "🐙🦑🐠🐟🐡🦈🐬🐳🐋🪼🦭🐢"
HOMES = {
    "ocean": SWIMMING + "🦞🦀🦐🪸🐚🤿🌊", "body": BEATING + "🫁🧠🩸🦴🦠🧬", "fire": "🔥🌋", "desert": "🐪🐫🌵🦂🏜",
    "space": "🚀🪐🌍🌎🌏🌑🌕🌙🛰☄🌌👽🛸🔭", "sky": "✈🚁🦅🕊🎈☁🌈🪂🦜", "ice": "🐧❄🧊⛄", "city": "🏙🏢🏛🗽🚗🚕🚌🚦",
    "nature": "🐝🌳🌲🌴🌻🌱🦋🐻🦊🐺🐸🐿🦌🐛🐞🐜🍄🦉🐒🦍🐘🦁🐅🐇"}
STOPS = re.compile(r"\b(stop(s|ped|ping)?|inactive|paus(e|es|ed)|shuts? (down|off))\b", re.I)
DENIED = re.compile(r"\b(never|not|without|nor)\b|n't\b", re.I)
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


def in_step(scene, spoken):
    """Let things appear, and hearts stop, when the voice says so. `spoken` is [(word, from, to)]."""
    end = spoken[-1][2]
    for number, thing in enumerate(scene["art"]):
        said = next((start for word, start, _ in spoken if any(
            re.sub(r"\W", "", word.lower()).startswith(name) for name in thing["name"].split() if len(name) > 2)), None)
        # The first one is there from the start, since the screen should never be empty.
        thing["from"] = 0 if not number else min((said or 0) + 0.15 * number, max(0, end - 0.9))
        if thing.pop("stops"):
            thing["stop"] = max(0.5, next((start for word, start, _ in spoken if STOPS.search(word)), end / 2))


def fetch(folder, emoji):
    """The file with this emoji, animated if possible, or None."""
    codes = [f"{ord(c):x}" for c in emoji if c != "\ufe0f"]
    name = "_".join(codes)
    for known in folder.glob(f"{name}.*"):
        return known
    for address, kind in ((MOVING.format(name), "webp"), (MOVING.format(name + "_fe0f"), "webp"), (STILL.format(name), "png")):
        try:
            data = web.download(address)
        except web.WebError:
            continue
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.{kind}").write_bytes(data)
        return folder / f"{name}.{kind}"
    return None


def plan(ask, lines, folder, online):
    """[{place, art: [{file, name, motion, stops}]}] with one scene for each line."""
    listed = "\n".join(f"{n}. {l['say']}" for n, l in enumerate(lines, 1))
    made = ask(DIRECTOR, f"The {len(lines)} lines:\n{listed}\n\nPlan the {len(lines)} scenes in order.", PLAN, steady=False)["lines"]
    scenes, found = [], {}
    for number, line in enumerate(lines):
        scene = made[number] if number < len(made) else {"motion": "pop", "place": "plain", "things": []}
        things = [e for t in scene["things"] for e in EMOJI.findall(t)][:3] or [by_name(line["show"])]
        for thing in filter(None, things):
            if thing not in found:
                known = next(folder.glob("_".join(f"{ord(c):x}" for c in thing if c != "\ufe0f") + ".*"), None)
                found[thing] = known or (fetch(folder, thing) if online else None)
        things = [t for t in things if found.get(t)]
        stop = STOPS.search(line["say"]) and not DENIED.search(line["say"])
        hearts = [n for n, t in enumerate(things) if t[0] in BEATING]
        # Of several hearts one stops, unless the line says that all do.
        stopping = (hearts if re.search(r"\b(all|both)\b", line["say"], re.I) else hearts[-1:]) if stop else []
        moves = [scene["motion"] if scene["motion"] == "zoom" and len(things) == 1 else
                 "beat" if t[0] in BEATING else "swim" if t[0] in SWIMMING else scene["motion"] for t in things]
        home = next((place for place, those in HOMES.items() if things and things[0][0] in those), scene["place"])
        scenes.append({"place": home, "art": [
            {"file": str(found[t]), "name": unicodedata.name(t[0], "").lower(), "motion": move, "stops": n in stopping}
            for n, (t, move) in enumerate(zip(things, moves))]})
    return scenes
