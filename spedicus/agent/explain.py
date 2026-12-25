"""Films a true script on the solid stage: people act out each line in 3D places, with things that can be cut open to see how they work.

The words come from shorts.py, which checks them against sources. The steps and the sounds are those of cartoon.py. The places, things
and people are built in stage/world.js, things.js and solid.js, and act.js moves them. A thing that is not among them is an emoji that is
blown up like a cushion.
"""
import base64
import json
import re
import unicodedata
from pathlib import Path

from . import art, cartoon, shorts, sound, web

WORKERS = ["farmer", "worker", "scientist", "cook", "king"]
PEOPLE = [*cartoon.PEOPLE[:-1], *WORKERS, "nobody"]
# What makes no sense when it is true: things that hug, talk or chase somebody.
SILLY = {"chases", "hits", "talks", "swallows", "climbs on", "opens the door", "knocks at the door", "grabs", "hides behind", "follows",
         "sits in your chair", "waves", "stinks"}
MOVES = [m for m in cartoon.MOVES if m not in SILLY]
CUT = "is cut open"
MOVES.append(CUT)
PLACES = [*cartoon.PLACES, "under the ground", "inside a machine"]
HINTS = {"under the ground": "underground soil root roots burrow burrows tunnel tunnels dirt buried", "inside a machine": "gear gears piston pistons turbine generator motor",
         **cartoon.HINTS}
INSIDE = re.compile(r"\b(inside|within|contains?|made (up )?of|full of|hidden|filled)\b", re.I)
ACTS = [a for a in cartoon.ACTS if a not in ("hugs", "is stuck", "locks the door", "hides", "cries")]
LABEL = re.compile(r"\$?\d[\d,.]*\d ?%?|\$?\d ?%?")

ROLE = "You make short films that explain something true, so that a child understands it. You do each task by filling in a form."
DIRECT = """You are the director. A voice tells the lines, and for one line at a time you choose what is seen.
- "a_picture": in one short sentence, what we see somebody do or what we see happen. It has to show exactly what the line says, so that someone \
without sound understands it too.
- "b_place": where that is: forest, farm, garden, beach, sea (under water), space, street, park, shop, kitchen, restaurant, office, school, hospital, \
roof, bedroom, living room, inside the body, under the ground (the earth is cut open), inside a machine or another one of the list. A hot far country is forest or farm, a factory is office. Stay where the story is, until \
it goes somewhere else. "nowhere" is a bright background, for a number or an idea.
- "c_night": true if it is dark.
- "d_who": who does it: farmer, worker, scientist, cook, king, you (who is watching), mom, dad, grandma, kid, friend, boss or nobody. "nobody" if only the thing matters.
- "e_does": what that person does with the thing or beside it.
- "f_feels": their face.
- "g_thing": the thing that the line is about.
- "h_thing_does": what happens to the thing: falls (from above), flies in, grows, shrinks, shakes, spins, floats away, melts, multiplies, explodes, \
burns, splashes, jumps, runs, breaks, glows or is cut open (to see what is inside or how it works). "sits" only if nothing happens to it.
- "i_thing_feels": calm.
- "j_size": how big the thing is: small, big or giant.
- "k_camera": "close on thing" to look at it, "close on face" for a feeling, "zoom out" to show how many or how big, "zoom in" for a surprise, \
"shake" for a shock, otherwise "push in".
- "l_word": the one word of the line at which it happens, copied from the line.
- "m_shout": empty.
It gets worse from line to line, and then it turns. After a surprise, show the face of somebody who saw it.
Each picture must differ from the one before in what is done, and in the camera."""
# Films that people watched to the end, directed line by line in the same form. The one that is most like the new film is its example.
FILMS = json.loads((Path(__file__).with_name("stage") / "films.json").read_text(encoding="utf-8"))
KIND = cartoon.form(kind=[f["kind"] for f in FILMS.values()])
THINGS = """You choose the props for a short film. For each line, give 1 or 2 emoji of the things that it talks about, the most important first: the animal, plant, \
food, tool, machine or stuff itself. If the line says "it", show what "it" is. Show the same thing with the same emoji in every line. No faces, people, \
hands, arrows, signs or symbols."""
PROPS = cartoon.form(lines={"type": "array", "items": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 2}})
OPENING = """This is the script of a short video that answers: {question}
{lines}

Write one line that comes before all of these and makes everybody listen. It talks to "you" and puts you right in the middle of it. In 9 to 17 everyday words, \
begin with "If you" or "When you", and end with the surprising or bad thing that then happens. These are such lines from other videos:
- If a mother rabbit leaves her babies in an open field, a fox finds them before sunrise.
- If you break a thermometer, the worst thing you can do is sweep it up.
- If you stick three blades on a pole and wait for wind, you get enough power for a house.
It may only say what the script says."""
CLOSING = """A short video answered this question: {question}
Turn the question into the last sentence of the video. Begin with "And that's how" or "And that's why". Use the words of the question and add nothing."""
COVER = """These words are written big on the first picture of a short video that answers: {question}
It begins: {first}
Give them in two lines of 1 to 3 short words each, such as "NEVER" and "VACUUM IT", or "WHY RABBITS" and "HIDE BABIES". Use words of the question or the line."""
AS_SAID = set("and that is s how why what the a an do does did it its you your so of to in on for with can when they their".split())
PERSON = re.compile("[\U0001f466-\U0001f487\U0001f600-\U0001f64f\U0001f90c-\U0001f91f\U0001f9d0-\U0001f9df\u261d\u2190-\u21ff\u2700-\u27bf]")


class Film(cartoon.Cartoon):
    """One film. The steps before the camera are those of any other short video."""
    role, rules, shown, people, acts, moves, places = ROLE, DIRECT, FILMS["making"]["lines"], PEOPLE, ACTS, MOVES, PLACES
    ending, solid, together, question, cover = cartoon.ENDING, True, 2, "", None

    def script(self, topic, seconds, words=""):
        kind = self.ask(ROLE, f"A short film will be about: {topic}\n\nWhat kind of story is that?", KIND)["kind"]
        self.shown = next(f["lines"] for f in FILMS.values() if f["kind"] == kind)
        self.like = "\n".join(row[0] for row in self.shown)
        script = super().script(topic, seconds, words)
        if not words and self.question and len(script["lines"]) > 2:
            self.frame(script)
        self.cover = self.covered(self.question or script["title"], script["lines"][0]["say"])
        return script

    def frame(self, script):
        """An opening that puts the listener in the middle of it, and an end that closes the circle. Both only say what is known."""
        self.box.tell("3. Writing the beginning and the end.")
        lines, known = script["lines"], " ".join(proof["copied"] for _, proof in self.checked)
        listed, wrong = "\n".join(f"- {l['say']}" for l in lines), ""
        for _ in range(3):
            self._go_on()
            say = " ".join(self.ask(ROLE, OPENING.format(question=self.question, lines=listed) + wrong, shorts.LINE, steady=not wrong)["say"].split())
            if re.match(r"(If|When) ", say) and re.search(r"[.!]$", say) and 7 <= len(say.split()) <= 20 and not any(shorts.repeats(say, l["say"]) for l in lines[1:]):
                proof = self.confirm(say, known)
                if proof["ok"]:
                    if shorts.repeats(say, lines[0]["say"]):  # It says the same, but better.
                        lines.pop(0)
                    lines.insert(0, {"say": say, "show": lines[0].get("show", ""), "ok": True})
                    self.checked.insert(0, (say, proof))
                    break
            wrong = f"\nThis was wrong, so write another one: {say}"
        end = " ".join(self.ask(ROLE, CLOSING.format(question=self.question), shorts.LINE)["say"].split())
        asked = {w[:5] for w in shorts.bare(self.question).split()}  # Become and becomes are the same.
        if re.match(r"And that(['\u2019]s| is) (how|why) ", end) and end.endswith(".") and all(
                w in AS_SAID or w[:5] in asked for w in shorts.bare(end.replace("\u2019", "'")).split()):
            lines.append({"say": end, "show": lines[-1].get("show", ""), "ok": True})

    def covered(self, question, first):
        """The two short lines on the first picture, made of words that the film says anyway, or None."""
        made = self.ask(ROLE, COVER.format(question=question, first=first), cartoon.form(a_top=str, b_bottom=str))
        cover = [" ".join(re.sub(r"[^\w '%$-]", "", made[k]).split()).upper() for k in ("a_top", "b_bottom")]
        said = {w[:5] for w in shorts.bare(f"{question} {first}").split()}
        fits = all(c and len(c) <= 18 for c in cover) and all(w in AS_SAID or w in ("never", "not", "this") or w[:5] in said for w in shorts.bare(" ".join(cover)).split())
        return cover if fits else None

    def props(self, lines):
        """{name: {"alive", "looks"}} and their pictures in self.drawn. Only what could be fetched is in it."""
        self.box.tell("5. Choosing the props.")
        listed = "\n".join(f"{n}. {l['say']}" for n, l in enumerate(lines, 1))
        made = self.ask(THINGS, f"The film is about: {self.topic}\n\nThe {len(lines)} lines:\n{listed}", PROPS)["lines"]
        cast, animals = {}, art.subjects(self.topic)
        for number, line in enumerate(lines):
            wanted = [e for t in (made[number] if number < len(made) else []) for e in art.EMOJI.findall(t) if not PERSON.match(e)][:2]
            line["props"] = []
            for emoji in art.cast(wanted, line["say"], animals) or list(filter(None, [art.by_name(line.get("show", ""))])):
                self._go_on()
                name = unicodedata.name(emoji[0], "").lower()
                if name and name not in cast and (file := art.still(self.box.home / "art", emoji, self.box.online)):
                    cast[name] = {"alive": False, "looks": name}
                    kind = "svg+xml" if file.suffix == ".svg" else file.suffix[1:]
                    self.drawn[name] = {"art": f"data:image/{kind};base64,{base64.b64encode(file.read_bytes()).decode()}"}
                if name in cast:
                    line["props"].append(name)
        return cast

    def shot(self, made, line, cast, before):
        """As in a cartoon, but the thing is one that belongs to the line, and the story may go somewhere else at any time."""
        mine = line.get("props") or []
        if made["g_thing"] not in mine and mine:
            made["g_thing"] = mine[0]
        shot = super().shot(made, line, cast, before)
        if mine and shot["thing"] not in mine:
            shot["thing"] = mine[0]
        shot["place"] = cartoon.place_of(line["say"], HINTS) or made["b_place"]
        shot["also"] = next((name for name in mine if name != shot["thing"]), "") if shot["who"] == "nobody" else ""
        number = LABEL.search(line["say"])  # A number is easier to keep in mind when it can be read as well.
        shot["shout"] = number[0].strip() if number and len(number[0]) <= 8 else ""
        if shot["thing_does"] in SILLY:
            shot["thing_does"] = "sits"
        if shot["thing"] and INSIDE.search(line["say"]):
            shot["thing_does"], shot["size"] = CUT, "giant" if shot["who"] == "nobody" else "big"
        if shot["thing_does"] == CUT and shot["does"] in ("holds", "eats", "throws", "gives"):
            shot["does"] = "points"
        # What is seen gets its name written beside it the first time, if the line says that name.
        name = shorts.bare(line.get("show", ""))
        named = name and not shot["shout"] and name not in self.named and len(name) <= 18 and all(
            shorts.stem(w) in {shorts.stem(s) for s in shorts.bare(line["say"]).split()} for w in name.split())
        shot["label"] = name if named else ""
        self.named.add(name)
        return shot

    def make(self, topic, seconds, words, place, voice, look="animated", music="auto", channel=""):
        self.drawn, self.trouble, self.music, self.topic, self.named = {}, "", music, topic, set()
        self.known(voice, music)
        for part in ("stage", "video", "voice"):  # First, so that hours of writing are not lost because a part cannot be fetched.
            self._addon(part)
        script = self.script(topic, seconds, words)
        lines = [{**l, "who": "narrator"} for l in script["lines"]]
        cast = self.props(lines)
        if not cast:
            self.notes.append("The artwork could not be reached, so there are only people in it.")
        shots = self.direct(lines, cast)
        if self.cover:
            shots[0]["cover"] = self.cover
        shots.append(self.goodbye(channel))
        lines.append({"say": self.ending, "who": "narrator"})
        spoken = self.speak(lines, voice)
        mood = "" if music in ("none", "effects") else music if music in sound.MUSIC else "curious"
        self.box.rest()
        video, length = self.film(lines, shots, spoken, mood)
        self.inspect(video, length)
        script["caption"] = f"{script['caption'].strip()}\n\n{cartoon.MADE_BY}"
        return self.pack({**script, "lines": lines}, video, [art.CREDIT] if cast else []), script, length

    report = shorts.Line.report
