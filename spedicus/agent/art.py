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
MOTIONS = ["swim", "beat", "fall", "zoom", "shake", "spin", "pop"]
PICTURE = "[\u203c-\u3299\U0001f000-\U0001faff]"
EMOJI = re.compile(f"{PICTURE}[\ufe0f\U0001f3fb-\U0001f3ff]*(?:\u200d{PICTURE}[\ufe0f\U0001f3fb-\U0001f3ff]*)*")

PLAN = {"type": "object", "required": ["lines"], "properties": {"lines": {"type": "array", "items": {
    "type": "object", "required": ["motion", "place", "things"], "properties": {
        "motion": {"type": "string", "enum": MOTIONS}, "place": {"type": "string", "enum": PLACES},
        "things": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3}}}}}}
DIRECTOR = """You plan the animation behind a short video. For each line of the script, show what it talks about:
- "things": 1 to 3 emoji for the things in that line, the most important first. For an octopus with three hearts, \
\U0001f419 in one line and \U0001fac0\U0001fac0\U0001fac0 in the next. Repeat one to show a number. Things, animals \
and places, not faces or symbols.
- "place": where it happens. Inside an animal or person is "body".
- "motion": "swim" for things that swim or fly past, "beat" for hearts and anything that pumps, "fall" for things \
that drop, "zoom" to go closer, "shake" for danger or force, "spin" for wheels and planets, "pop" for the rest.
Change the things or the motion from line to line, so that something new happens every few seconds."""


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
    """[{place, motion, art}] with one scene for each line."""
    listed = "\n".join(f"{n}. {l['say']}" for n, l in enumerate(lines, 1))
    made = ask(DIRECTOR, f"The {len(lines)} lines:\n{listed}\n\nPlan the {len(lines)} scenes in order.", PLAN)["lines"]
    scenes, found = [], {}
    for number, line in enumerate(lines):
        scene = made[number] if number < len(made) else {"motion": "pop", "place": "plain", "things": []}
        things = [e for t in scene["things"] for e in EMOJI.findall(t)][:3] or [by_name(line["show"])]
        for thing in filter(None, things):
            if thing not in found:
                known = next(folder.glob("_".join(f"{ord(c):x}" for c in thing if c != "\ufe0f") + ".*"), None)
                found[thing] = known or (fetch(folder, thing) if online else None)
        art = [str(found[t]) for t in things if found.get(t)]
        scenes.append({"place": scene["place"], "motion": scene["motion"], "art": art})
    return scenes
