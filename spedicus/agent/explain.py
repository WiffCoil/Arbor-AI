"""Films a true script on the solid stage: people act out each line in 3D places, with things that can be cut open to see how they work.

The words come from shorts.py, which checks them against sources. The steps and the sounds are those of cartoon.py. The places, things
and people are built in stage/world.js, things.js and solid.js, and act.js moves them. A thing that is not among them is an emoji that is
blown up like a cushion, if a line really names it. What there is no emoji of is looked up, drawn and kept; see wordbook.py.
"""
import base64
import json
import re
import unicodedata
from pathlib import Path

from . import addons, art, cartoon, likeness, paint, shorts, sound, web, wordbook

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
         **{place: " ".join(w for w in words.split() if w not in ("outside", "work", "wheel", "drives", "driving", "driver", "store", "living")) for place, words in cartoon.HINTS.items()}}
# (A motor that drives a wheel is no car, and what works is no office.)
INSIDE = re.compile(r"\b(inside|within|contains?|made (up )?of|full of|hidden|filled)\b", re.I)
COMPARED = re.compile(r",?\s*\b(?:just )?(?:like|as if|as though)\b[^.,;!?]*|\s*\bas \w+ as [^.,;!?]*", re.I)
ACTS = [a for a in cartoon.ACTS if a not in ("hugs", "is stuck", "locks the door", "hides", "cries")]
LOUD = {"burns": r"\b(burn|fire|flame|ignit|blaz|lit\b)", "explodes": r"\b(explo|burst|bang|blow|blew|boom|pop)", "melts": r"\b(melt|thaw|soft|liquid|drip)",
        "breaks": r"\b(break|broke|crack|smash|snap|split|shatter|fall apart)", "multiplies": r"\b(\d|many|more|thousand|million|billion|hundred|every|all|full|lots|dozen|two|three)"}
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
food, tool, machine or stuff itself, not what it is only compared with. If the line says "it", show what "it" is. Show the same thing with the same emoji in every line. No faces, people, \
hands, arrows, signs or symbols."""
INNER = ("inside the body", "inside a machine", "under the ground")
HOME = """Think of {thing}, in a film that answers: {topic}
- "a_who": who uses it or has it, and what for, in a few words.
- "b_home": the one place of the list where people normally see it."""  # In one form with the props, he once put a fridge on a farm.
LIVES = cartoon.form(a_who={"type": "string", "maxLength": 80}, b_home=[p for p in PLACES if p not in INNER])
NEW = 3  # Things to look up and draw for one film, at most. Without a graphics card, one drawing takes some 10 minutes, so then it is 1.
PROPS = cartoon.form(lines={"type": "array", "items": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 2}})
CHAIN = """You find out how something really works, before a film is made about it.
{notes}The film is about: {topic}
- "a_question": the one question about it that everybody has asked themselves. It begins with How or Why, and has at most 12 words.
- "b_steps": how it really goes, 5 to 8 short sentences in the right order: what is there at the beginning, what that does, what happens because of it, and so on, \
until the question is answered. Each names the thing or the part that does it, and says where it is and what then happens. Only what you know for certain.
- "c_surprise": the one thing about it that most people do not know or have wrong.
- "d_moment": what you do with it at home or outside, and the strange or bad thing that then happens: "You ..., and ...", in the present tense, at most 14 words. \
It names the thing the film is about."""
STORY = """You explain things so well that nobody stops watching. You talk to one person, like a funny friend who knows a secret. A film shows what you say, one picture for \
each line.

Write {count} lines, each on its own line, with one or two short spoken sentences of everyday words.
Line 1: a moment in the life of "you", in which something strange or bad happens. We are in the middle of it at once, and hear what thing it is about.
Line 2: the question that everybody now asks, with a question mark. What one would think first is wrong.
Then the answer as one story, never as a list of facts. Each line tells one of the steps below, in their order, as if the part in it were somebody with a job: \
what it wants, what is in its way, and what happens because of that. No other parts and no other events than in the steps. \
When a part comes in, say its name and what it does. Compare only two or three times in all, and only with a thing from home that really does the same: "like a slide". \
Each line follows from the one before: But, So, Now, Because.
After the middle comes the surprise: "And here's the strange part".
The last line begins with So. It goes back to the moment of line 1 in new words, and now we see it differently. Nothing about what we learn, and no goodbye.

This is how you told why a toilet flushes without a pump:
{example}

Now another one, with other things and other comparisons. These are the steps, and nothing else is true:
{steps}
What most people do not know: {surprise}
The moment it begins with: {moment}

Only the {count} lines, each on its own line. The question is: {question}"""
EXAMPLE = """You pour one bucket of water into a toilet, and it flushes all by itself.
No pump, no motor, no power. So who is pulling?
Look behind the bowl. The pipe goes up, bends over and drops down again, like a slide.
Some water always sits in that bend. It's a plug that keeps the smell of the sewer out of your bathroom.
But that plug has a problem. It keeps your water in, too.
So the tank throws everything it has into the bowl at once.
Now the water climbs over the top of the bend and slides down the other side.
And here's the strange part: falling water pulls the water behind it along, like a chain.
It drags the whole bowl down with it, until it swallows some air. Gulp! That's the noise you hear.
So nobody pushes your toilet empty. The water pulls itself out, and leaves a little behind to guard the door."""
END = """A short film answers: {question}
{lines}

Only its last line is missing. "say": one spoken sentence of 8 to 18 everyday words that begins with "So". It goes back to the first moment in new words, and now that \
we know the answer it looks different, a little funny. Like: "So nobody pushes your toilet empty. The water pulls itself out." Nothing new, no lesson and no goodbye."""
PACK = """This is what a short film says:
{lines}

- "a_shows": for each of the {count} lines the part or thing that it is about, 1 to 3 words of the line, never what that is only compared with.
- "d_title": at most 8 words, a question or a riddle. "e_post": one or two sentences to post with it, which say only what the film says. "f_hashtags": 3 to 5 words without #."""
TRUTH = """{notes}{before}Sentence: "{say}"
- "a_how": how this really goes, as an encyclopedia for children would say it, in one short sentence.
- "b_true": is the sentence true, too? yes if it says the same in other or simpler words, or something else that is also true. \
no if it says the opposite or something made up. A comparison ("like a slide") or a joke is fine if what it stands for is true."""  # Asked for mistakes first, a small model finds some in everything.
FITS = """{notes}This is how it really goes, step by step:
{steps}

{before}Sentence: "{say}"
- "a_how": what really happens at that point, in one short sentence: which part does what, and where the thing goes.
- "b_true": yes if the sentence tells the same in other or simpler words, or fits with it. no if something in it goes the other way round, goes somewhere else, or is done by \
a part that does not do that. A comparison ("like a slide") or a joke is fine if what it stands for is true."""  # Without the steps, it thinks of an oven when a line is about a fridge.
COUNTED = re.compile(r"\d+|\b(?:hundred|thousand|[mb]illion|percent)", re.I)
NO_NUMBER = "No source gives this number. Say it without a number."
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


def says(say, name):
    """Whether a line names a thing. The last word of its name counts: "hot gas" is no hot dog."""
    words = [w for w in name.split() if w not in ("face", "sign", "symbol")]
    return bool(words) and not shorts.new_words(words[-1], say, say)


def plain(say):
    """(a line without its comparisons, the comparisons). "It hums like a bear" is about what hums, not about a bear."""
    left = COMPARED.sub("", say).strip()
    return (left, " ".join(COMPARED.findall(say))) if len(left.split()) > 2 else (say, "")


class Film(cartoon.Cartoon):
    """One film. The steps before the camera are those of any other short video."""
    role, rules, shown, people, acts, moves, places = ROLE, DIRECT, FILMS["making"]["lines"], PEOPLE, ACTS, MOVES, PLACES
    ending, solid, together, question, steps, cover, by_heart, star, home = cartoon.ENDING, True, 2, "", "", None, True, "", ""

    def script(self, topic, seconds, words=""):
        kind = self.ask(ROLE, f"A short film will be about: {topic}\n\nWhat kind of story is that?", KIND)["kind"]
        self.shown = next(f["lines"] for f in FILMS.values() if f["kind"] == kind)
        self.like = "\n".join(row[0] for row in self.shown)
        script = super().script(topic, seconds, words)
        self.cover = self.covered(self.question or script["title"], script["lines"][0]["say"])
        return script

    def tell(self, topic, seconds, facts):
        """First how it really goes, step by step and checked, then a story made of that, and then every line of it is checked again.
        Written in one go, a small model either lists facts that have nothing to do with each other, or tells something lively and wrong."""
        self.box.tell("2. Finding out how it really goes.")
        count = max(6, round(seconds * shorts.PACE / 14))
        text = {"type": "string", "maxLength": 130}  # Without an end, a small model sometimes writes one note forever.
        chain = self.ask("You explain how things work, only with what is true.", CHAIN.format(topic=topic, notes=f"What sources say:\n{facts[:6000]}\n\n" if facts else ""),
                         cartoon.form(a_question=text, b_steps=cartoon.rows(text, 4, 8), c_surprise=text, d_moment=text))
        self.question, steps = " ".join(chain["a_question"].split())[:160], []
        for step in [*chain["b_steps"], chain["c_surprise"]]:
            self._go_on()
            step = " ".join(step.split())
            if self.near(step):  # Where no source says anything about it, what he thought out as a whole is better than what he thinks of one sentence.
                proof, how = self.holds(step, " ".join([self.question, *steps[-1:]]))
                step = step if proof or how == NO_NUMBER else how
            steps.append(step)
        self.steps = "\n".join(f"- {s}" for s in steps)
        self.box.tell("3. Making a story of it.")
        told = self.ask(ROLE.split(" You do each")[0], STORY.format(count=count, example=EXAMPLE, steps="\n".join(f"- {s}" for s in steps[:-1]), surprise=steps[-1], moment=chain["d_moment"],
                                                                    question=self.question), None, steady=False)
        says = self.spoken_lines(told, count + 3)
        pack = self.ask(ROLE, PACK.format(lines="\n".join(f"{n}. {s}" for n, s in enumerate(says, 1)), count=len(says)), cartoon.form(
            a_shows={**cartoon.rows({"type": "string", "maxLength": 40}, len(says), len(says))}, d_title=text, e_post={"type": "string", "maxLength": 260}, f_hashtags=cartoon.rows(text, 3, 5)))
        lines, checked = [], []
        for number, say in enumerate(says, 1):
            self._go_on()
            self.box.tell(f"3. Checking line {number} of {len(says)}.")
            line = {"show": pack["a_shows"][number - 1] if number <= len(pack["a_shows"]) else "", "ok": True}
            before = lines[-1]["say"] if lines else ""
            if say.endswith("?"):  # A question claims nothing.
                lines.append({**line, "say": say})
                continue
            proof, why = self.holds(say, before)
            if not proof:  # Once more, now that it is known what was wrong.
                again = " ".join(self.ask(ROLE, f"A short film answers: {self.question}\n" + (f"It just said: {before}\n" if before else "") +
                                          f"Then it says: {say}\nThat is not right. This is: {why}\nWrite that line again so that it is true" + (" and still follows on. One spoken sentence of 7 to 16 everyday words." if lines else
                                          ". It is the first line: a moment at home in which something strange happens, told to somebody: \"You ...\". One sentence of 7 to 16 everyday words."), shorts.LINE)["say"].split())
                if not any(shorts.repeats(again, l["say"]) for l in lines):
                    say, proof = again, self.holds(again, before)[0]
            if proof:
                lines.append({**line, "say": say})
                checked.append((say, proof))
        asks = next((l for l in lines[:3] if "?" in l["say"]), None)  # The question is what makes one want to see the end.
        whole = f"So {self.question[:1].lower()}{self.question[1:].rstrip('?.')}?"
        if asks and len(asks["say"].split()) < 3:
            asks["say"] = whole
        elif lines and not asks:
            lines.insert(1, {"say": whole, "show": lines[0]["show"], "ok": True})
        if len(lines) > 3 and not re.match(r"(so|and that|next time|now you)\b", lines[-1]["say"], re.I):  # Without an end, it just stops.
            end = " ".join(self.ask(ROLE, END.format(question=self.question, lines="\n".join(l["say"] for l in lines)), shorts.LINE)["say"].split())
            if not any(shorts.repeats(end, l["say"]) for l in lines) and (proof := self.holds(end, lines[-1]["say"])[0]):
                lines.append({"say": end, "show": lines[0]["show"], "ok": True})
                checked.append((end, proof))
        if len(lines) < max(4, count * 0.6):
            self.question = self.steps = ""
            return super().tell(topic, seconds, facts) if facts else None
        script = {"title": " ".join(pack["d_title"].split()).strip('."')[:100], "caption": pack["e_post"].strip(), "hashtags": pack["f_hashtags"], "lines": lines}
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

    def spoken_lines(self, told, most):
        """What he told, one line for each picture."""
        says = []
        for line in told.replace("**", "").splitlines():
            line = re.sub(r"^\W*(line )?\d+\s*[.:)]\s*|^[-*\u2022]\s*", "", line.strip(), flags=re.I).strip().strip('"')
            half = shorts.split_script(line)
            for say in [line] if len(line) <= 130 or len(half) < 2 else [" ".join(half[:len(half) // 2]), " ".join(half[len(half) // 2:])]:
                if re.search(r"\w", say) and not any(shorts.repeats(say, known) for known in [*says, *EXAMPLE.splitlines()]):
                    says.append(say)
        return says[:most - 1] + says[-1:] if len(says) > most else says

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
        found = self.ask("You check the sentences of a science show for children.", (FITS if self.steps else TRUTH).format(
            say=say, steps=self.steps, before=f'They just said: "{before}"\n' if before else "", notes=f"What sources say:\n{notes}\n\n" if notes else ""),
            cartoon.form(a_how={"type": "string", "maxLength": 160}, b_true=["yes", "no"]))
        if found["b_true"] == "no":
            return None, found["a_how"]
        for sentence in notes.split("\n") if notes else ():
            if not shorts.new_words(say, sentence, sentence):  # A source says it in nearly the same words.
                return {"ok": True, "copied": sentence, "where": next((name for name, text in self.whole or self.sources if sentence[:60] in text), "The sources")}, ""
        if any(n not in shorts.bare(notes).split() for n in COUNTED.findall(say.lower())):  # A number is quickly made up.
            return None, NO_NUMBER
        return {"ok": True, "copied": found["a_how"], "where": COMMON}, ""

    def report(self):
        text = shorts.Line.report(self)
        return text.replace(shorts.CONFIRMED, CHECKED, 1) if any(result["where"] == COMMON for _, result in self.checked) else text

    def covered(self, question, first):
        """The two short lines on the first picture, made of words that the film says anyway, the question itself if he finds none, or None."""
        made = self.ask(ROLE, COVER.format(question=question, first=first), cartoon.form(a_top=str, b_bottom=str))
        cover = [" ".join(re.sub(r"[^\w '%$-]", "", made[k]).split()).upper() for k in ("a_top", "b_bottom")]
        said = {w[:5] for w in shorts.bare(f"{question} {first}").split()}
        fits = all(c and len(c) <= 18 for c in cover) and all(w in AS_SAID or w in ("never", "not", "this") or w[:5] in said for w in shorts.bare(" ".join(cover)).split())
        if fits:
            return cover
        asked = question.upper().replace(" ACTUALLY", "").replace(" REALLY", "").split()
        halves = [[" ".join(asked[:n]), " ".join(asked[n:])] for n in range(1, len(asked))]
        return min((h for h in halves if max(map(len, h)) <= 18), key=lambda h: abs(len(h[0]) - len(h[1])), default=None)

    def props(self, lines):
        """{name: {"alive", "looks"}} and their pictures in self.drawn. Only what could be fetched is in it."""
        self.box.tell("5. Choosing the props.")
        listed = "\n".join(f"{n}. {l['say']}" for n, l in enumerate(lines, 1))
        made = self.ask(THINGS, f"The film is about: {self.topic}\n\nThe {len(lines)} lines:\n{listed}", PROPS)
        cast, animals, told = {}, art.subjects(self.topic), [plain(l["say"]) for l in lines]
        whole = " ".join([self.topic, *(say for say, _ in told)])
        # A film about a fridge shows a fridge. It plays where that stands, unless the lines themselves go to several places.
        star = built(self.topic) or next((e for e in animals), "") or built(told[0][0])
        moves = len({p for say, _ in told if (p := cartoon.place_of(say, HINTS)) and p not in INNER}) > 1

        def fetched(name, emoji=""):
            """Whether it can be shown. If so, it is in the cast."""
            self._go_on()
            if name in BUILT:
                cast[name] = {"alive": False, "looks": name}
            elif name and name not in cast and (file := art.still(self.box.home / "art", emoji, self.box.online)):
                cast[name] = {"alive": False, "looks": name}
                kind = "svg+xml" if file.suffix == ".svg" else file.suffix[1:]
                self.drawn[name] = {"art": f"data:image/{kind};base64,{base64.b64encode(file.read_bytes()).decode()}"}
            return name in cast

        def called(emoji):
            return unicodedata.name(emoji[0], "").lower()

        self.star = (star if star in BUILT else called(star)) if star else ""
        if not fetched(self.star, star):
            self.star = ""
        self.home = "" if moves else self.ask("You know where things belong.", HOME.format(thing=self.star or self.topic, topic=self.question or self.topic), LIVES)["b_home"]
        room = 1 if self.box.card_room() == 0 else NEW

        def learned(word, say):
            """The name of a thing that was looked up and drawn, or "". Nothing is put in its place."""
            nonlocal room
            if not word or not says(say, word):
                return ""
            try:
                entry = self.words.learn(word, self.question or self.topic)
                if not entry or not entry["seen"]:  # An idea, or nobody has a picture of it.
                    return ""
                name = entry["word"]
                if name not in cast:
                    if not entry["drawn"]:
                        if not room or not self.box.online:
                            return ""
                        room -= 1
                    art_ = self.words.drawing(entry).read_bytes()
                    cast[name], self.drawn[name] = {"alive": False, "looks": name}, {"own": True, "art": f"data:image/png;base64,{base64.b64encode(art_).decode()}"}
                return name
            except (RuntimeError, web.WebError, paint.PaintError, likeness.LikenessError, addons.AddonError, OSError) as exc:
                self._go_on()  # Stopped by the user.
                self.notes.append(f"{word} is not in the film, because it could not be looked up or drawn. {exc}")
                return ""

        for number, (line, (say, like)) in enumerate(zip(lines, told)):
            wanted = [e for t in (made["lines"][number] if number < len(made["lines"]) else []) for e in art.EMOJI.findall(t) if not PERSON.match(e)][:2]
            jokes = [e for e in wanted if like and not shorts.new_words(called(e).split()[0], like, like)]
            wanted = [e for e in wanted if e not in jokes]
            show = line.get("show", "") if not like or not shorts.new_words(line.get("show", ""), say, say) else ""
            solid = built(show) or built(say)
            # Only what the film talks about, never what a word of it brings to mind.
            chosen = [e for e in [*art.cast(wanted, say, animals), *([] if solid else filter(None, [art.by_name(show)]))] if says(whole, called(e)) or e in animals]
            pairs = ([(solid, "")] if solid else []) + [(built(called(e)) or called(e), e) for e in chosen]
            if not built(show) and not any(says(show, name) for name, _ in pairs) and (new := learned(wordbook.tidy(show), say)):
                pairs.insert(0, (new, ""))
            found = dict.fromkeys(name for name, emoji in pairs if fetched(name, emoji))
            named = any(says(say, name) for name in found)
            lead = [self.star] if self.star and (not named or say.endswith("?") or number in (0, len(lines) - 1)) else []
            line["props"] = list(dict.fromkeys([*lead, *found])) or ([self.star] if self.star else [])
            joke = built(like) or (called(jokes[0]) if jokes else "")
            joke = joke if joke not in line["props"] and fetched(joke, jokes[0] if jokes else "") else ""
            line["joke"] = joke or (line["props"][1] if lead and len(line["props"]) > 1 else "")  # It stands beside the thing, never in its place.
        return cast

    def shot(self, made, line, cast, before):
        """As in a cartoon, but the thing is one that belongs to the line, and the story may go somewhere else at any time."""
        mine, (say, _) = line.get("props") or [], plain(line["say"])
        if made["g_thing"] not in mine and mine:
            made["g_thing"] = mine[0]
        shot = super().shot(made, {**line, "say": say}, cast, before)
        if mine and shot["thing"] not in mine:
            shot["thing"] = mine[0]
        inner = made["b_place"] in INNER and INSIDE.search(say) and shot["thing"] != self.star
        shot["place"] = cartoon.place_of(say, HINTS) or (self.home if self.home and not inner else made["b_place"])
        if self.home and shot["who"] not in ("nobody", "you") and shot["who"] not in shorts.bare(say):
            shot["who"] = "you"  # One person to follow, from the first picture to the last.
        shot["also"] = line.get("joke") or (next((name for name in mine if name != shot["thing"]), "") if shot["who"] == "nobody" else "")
        number = LABEL.search(line["say"])  # A number is easier to keep in mind when it can be read as well.
        shot["shout"] = number[0].strip() if number and len(number[0]) <= 8 else ""
        if shot["thing_does"] in SILLY or shot["thing_does"] == "floats away" and not re.search(r"\b(float|ris|rose|fl[iy]|flew|drift|lift|carr|blow)", line["say"], re.I):
            shot["thing_does"] = "sits"  # A house stays where it is.
        if shot["thing_does"] in LOUD and not re.search(LOUD[shot["thing_does"]], line["say"], re.I):
            shot["thing_does"] = "sits"  # Warm gas does not set a fridge on fire.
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
        self.drawn, self.trouble, self.music, self.topic, self.named, self.words = {}, "", music, topic, set(), wordbook.Book(self.box)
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
