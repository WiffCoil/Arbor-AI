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

from . import art, cartoon, shorts, sound

WORKERS = ["farmer", "worker", "scientist", "cook", "king"]
PEOPLE = [*cartoon.PEOPLE[:-1], *WORKERS, "nobody"]
# What makes no sense when it is true: things that hug, talk or chase somebody.
SILLY = {"chases", "hits", "talks", "swallows", "climbs on", "opens the door", "knocks at the door", "grabs", "hides behind", "follows",
         "sits in your chair", "waves", "stinks"}
MOVES = [m for m in cartoon.MOVES if m not in SILLY]
CUT = "is cut open"
MOVES.append(CUT)
COMMON = "COMMON KNOWLEDGE"
CHECKED = f"Every line was checked. No source that was read says those marked {COMMON}, so look at them before you post the video."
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
STORY = """You explain how something works or why something happens, in a short film that a child understands and that everybody watches to the end.
Fill in:
- "a_question": the one question that the film answers. It begins with How or Why.
- "b_steps": first think. How does it really go, from the beginning to the end? 5 to 9 short notes in the right order: what is there first, what that does, \
what is still missing or goes wrong, what solves that, until the question is answered. Only what you know for certain.
- "c_lines": what the voice says, one line for each picture. "say" is a spoken sentence of 7 to 16 everyday words, "show" is the thing that a photo of it would show, 1 to 3 words.
  Line 1 puts "you" in the middle of it: "If you ..." or "When you ...", something you do or have at home, and the surprising or bad thing that then happens to you.
  Then the story, one step at a time. Each line follows from the one before: But, So, Now, And, Then. A problem, how it is solved, the next problem. Name each \
part when it comes in, and say what it does and why. Say it, do not hint at it. No jokes, no question, no other topic.
  The last line closes the circle: "And that's how ..." or "And that's why ...".
- "d_title": at most 8 words. "e_post": one or two sentences to post with it, which say only what the film says. "f_hashtags": 3 to 5 words without #.

This is such a film. It answers: How does a toilet flush without a pump?
{example}"""
EXAMPLE = """If you pour one bucket of water into a toilet, it flushes all by itself.
There's no pump and no motor. The secret is a bend in the pipe behind the bowl.
That bend always keeps some water in it, so the smell of the sewer can't come up.
But now the water in the bowl can't get out either.
So you press the lever, and the whole tank falls into the bowl at once.
The water climbs over the top of the bend and fills the pipe behind it.
And as it falls down the other side, it pulls everything else along with it.
It pulls until some air gets in. That's the gurgle that you hear.
Then the tank fills up again, and a float shuts off the water.
And that's how a toilet empties itself with nothing but falling water."""
TRUTH = """{notes}{before}Sentence: "{say}"
- "a_how": how this really goes, as an encyclopedia for children would say it, in one short sentence.
- "b_true": is the sentence true, too? yes if it says the same in other or simpler words, or something else that is also true. \
no if it says the opposite or something made up."""  # Asked for mistakes first, a small model finds some in everything.
COUNTED = re.compile(r"\d+|\b(?:hundred|thousand|[mb]illion|percent)", re.I)
COVER = """These words are written big on the first picture of a short video that answers: {question}
It begins: {first}
Give them in two lines of 1 to 3 short words each, such as "NEVER" and "VACUUM IT", or "WHY RABBITS" and "HIDE BABIES". Use words of the question or the line."""
AS_SAID = set("and that is s how why what the a an do does did it its you your so of to in on for with can when they their".split())
PERSON = re.compile("[\U0001f466-\U0001f487\U0001f600-\U0001f64f\U0001f90c-\U0001f91f\U0001f9d0-\U0001f9df\u261d\u2190-\u21ff\u2700-\u27bf]")


# What stands on the stage in 3D, and what else it is called. The names are those in stage/things.js.
BUILT = json.loads((Path(__file__).with_name("stage") / "things.json").read_text(encoding="utf-8"))
CALLED = {tuple(shorts.stem(w).rstrip("e") for w in shorts.bare(call).split()): name for name, others in BUILT.items() for call in (*filter(None, others.split("; ")), name)}


def built(text):
    """The thing on the stage that a text names, the longest name first, or ""."""
    row = [shorts.stem(w).rstrip("e") for w in shorts.bare(text).split()]
    return next((CALLED[said] for size in (3, 2, 1) for n in range(len(row) - size + 1) if (said := tuple(row[n:n + size])) in CALLED), "")


class Film(cartoon.Cartoon):
    """One film. The steps before the camera are those of any other short video."""
    role, rules, shown, people, acts, moves, places = ROLE, DIRECT, FILMS["making"]["lines"], PEOPLE, ACTS, MOVES, PLACES
    ending, solid, together, question, cover = cartoon.ENDING, True, 2, "", None

    def script(self, topic, seconds, words=""):
        kind = self.ask(ROLE, f"A short film will be about: {topic}\n\nWhat kind of story is that?", KIND)["kind"]
        self.shown = next(f["lines"] for f in FILMS.values() if f["kind"] == kind)
        self.like = "\n".join(row[0] for row in self.shown)
        script = super().script(topic, seconds, words)
        self.cover = self.covered(self.question or script["title"], script["lines"][0]["say"])
        return script

    def tell(self, topic, seconds, facts):
        """The whole story first, so that it hangs together, and then every line of it is checked. The other way round, a small model
        picks whatever is odd in the sources and tells things that have nothing to do with each other."""
        self.box.tell("2. Writing the story.")
        count = max(5, round(seconds * shorts.PACE / 12.5))
        row = {"type": "object", "required": ["say", "show"], "properties": {"say": {"type": "string", "maxLength": 130}, "show": {"type": "string", "maxLength": 40}}}
        text = {"type": "string", "maxLength": 110}  # Without an end, a small model sometimes writes one note forever.
        made = self.ask(ROLE, f"{STORY.format(example=EXAMPLE)}\n\nNow a film about: {topic}\nWrite {count} lines.", cartoon.form(
            a_question=text, b_steps=cartoon.rows(text, 4, 9), c_lines=cartoon.rows(row, max(4, count - 1), count + 2), d_title=text, e_post={"type": "string", "maxLength": 260}, f_hashtags=cartoon.rows(text, 3, 5)))
        self.question, lines, checked = " ".join(made["a_question"].split())[:160], [], []
        for number, line in enumerate(made["c_lines"], 1):
            self._go_on()
            self.box.tell(f"3. Checking line {number} of {len(made['c_lines'])}.")
            say = " ".join(line["say"].split())
            last = number == len(made["c_lines"])
            if not re.search(r"\w", say) or not last and any(shorts.repeats(say, l["say"]) for l in lines):
                continue
            before = lines[-1]["say"] if lines else ""
            proof, why = self.holds(say, before)
            if not proof:  # Once more, now that it is known what was wrong.
                again = " ".join(self.ask(ROLE, f"A short film answers: {self.question}\n" + (f"It just said: {before}\n" if before else "") +
                                          f"Then it says: {say}\nThat is not right. This is: {why}\nWrite that line again so that it is true and still follows on. One spoken sentence of "
                                          "7 to 16 everyday words.", shorts.LINE)["say"].split())
                if not any(shorts.repeats(again, l["say"]) for l in lines):
                    say, proof = again, self.holds(again, before)[0]
            if proof:
                lines.append({"say": say, "show": line["show"], "ok": True})
                checked.append((say, proof))
        if len(lines) < max(4, count * 0.6):
            self.question = ""
            return super().tell(topic, seconds, facts)
        script = {"title": " ".join(made["d_title"].split()).strip('."')[:100], "caption": made["e_post"].strip(), "hashtags": made["f_hashtags"], "lines": lines}
        for part, instead in (("title", lines[0]["say"].rstrip(".")[:100]), ("caption", f"{lines[0]['say']} {self.question}")):
            proof = self.holds(script[part])[0] if script[part] else None
            if proof:
                checked.append((script[part], proof))
            else:
                script[part] = instead
        self.checked, self.doubts, self.sure = checked, [], True
        if common := [say for say, proof in checked if proof["where"] == COMMON]:
            self.notes.append(f"{len(common)} of {len(checked)} lines are common knowledge that no source I read says in these words. facts.txt shows which.")
        return script

    def near(self, say, most=4):
        """The sentences of the sources that have most to do with this line, in their own order. Words that are rare in the sources count for more."""
        known = [(name, s) for name, text in self.whole or self.sources for s in shorts.split_script(text) if 30 <= len(s) <= 420 and s[0].isalnum()]
        stems = [{shorts.stem(w) for w in shorts.words(s)} for _, s in known]
        rare = {w: 1 / (1 + sum(w in s for s in stems)) for w in {shorts.stem(w) for w in shorts.words(say)}}
        some = [n for n in range(len(known)) if len(stems[n] & set(rare)) > 1]  # One word in common is not about the same.
        best = sorted(some, key=lambda n: -sum(v for w, v in rare.items() if w in stems[n]))[:most]
        return "\n".join(known[n][1] for n in sorted(best))

    def holds(self, say, before=""):
        """(what the line rests on, "") or (None, how it really is)."""
        notes = self.near(say)
        found = self.ask("You check the sentences of a science show for children.", TRUTH.format(
            say=say, before=f'They just said: "{before}"\n' if before else "", notes=f"What sources say:\n{notes}\n\n" if notes else ""),
            cartoon.form(a_how={"type": "string", "maxLength": 160}, b_true=["yes", "no"]))
        if found["b_true"] == "no":
            return None, found["a_how"]
        for sentence in notes.split("\n") if notes else ():
            if not shorts.new_words(say, sentence, sentence):  # A source says it in nearly the same words.
                return {"ok": True, "copied": sentence, "where": next((name for name, text in self.whole or self.sources if sentence[:60] in text), "The sources")}, ""
        if any(n not in shorts.bare(notes).split() for n in COUNTED.findall(say.lower())):  # A number is quickly made up.
            return None, "No source gives this number. Say it without a number."
        return {"ok": True, "copied": found["a_how"], "where": COMMON}, ""

    def report(self):
        text = shorts.Line.report(self)
        return text.replace(shorts.CONFIRMED, CHECKED, 1) if any(result["where"] == COMMON for _, result in self.checked) else text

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
            solid = built(line.get("show", "")) or built(line["say"])
            chosen = art.cast(wanted, line["say"], animals) or ([] if solid else list(filter(None, [art.by_name(line.get("show", ""))])))
            for name, emoji in ([(solid, "")] if solid else []) + [(unicodedata.name(e[0], "").lower(), e) for e in chosen]:
                self._go_on()
                if name in line["props"]:
                    continue
                if name in BUILT:
                    cast[name] = {"alive": False, "looks": name}
                elif name and name not in cast and (file := art.still(self.box.home / "art", emoji, self.box.online)):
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
        if shot["thing_does"] in SILLY or shot["thing_does"] == "floats away" and not re.search(r"\b(float|ris|rose|fl[iy]|flew|drift|lift|carr|blow)", line["say"], re.I):
            shot["thing_does"] = "sits"  # A house stays where it is.
        if not before and shot["who"] == "nobody" and re.match(r"\W*(if|when|every time|whenever)?\s*you\b", line["say"], re.I):
            shot.update(who="you", does="stands")  # What happens to "you" at the start is seen happening to somebody.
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
