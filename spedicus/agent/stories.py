"""How Spedicus writes a story that hangs together.

A small model that is simply told to write a story strings sentences together: each one fits the last, and nothing fits the
beginning. So he works the way writers do. First a plan in which every step is caused by the one before it and the end is
known from the start, then one part at a time with the plan and everything written so far in front of him, and then he
reads it like a stranger would. What a program can check is checked by the program.
"""
import json
import re

from . import cartoon, shorts, web

NOTHING = "NOTHING USEFUL"  # What the reader of a web page says; see tools.py.

form, rows = cartoon.form, cartoon.rows
ROLE = "You are a storyteller. You write plain, clear stories in which everything has a reason. You do each task by filling in a form."
# What he knows about the craft. Each is one thing to do, with the reason, because a small model does little with "be coherent".
CRAFT = [
    "One person wants one thing, badly, and the reader knows why. Say it early and in plain words.",
    "Join what happens with BECAUSE OF THAT or BUT, never with AND THEN. If a part could be left out and nothing would change, leave it out.",
    "Every try makes things worse or different, because of exactly what was done.",
    "What saves the day was there from the start. Nothing helpful falls from the sky at the end.",
    "The ending answers the question of the beginning: do they get it, and what did it cost or change?",
    "Few people, few places. Nobody new comes in after the middle.",
    "Show it: what they do, what they say, what is in their hands. Not what they feel about life in general.",
]
PLAN = [  # The fields of the plan, in the order in which he thinks. The end comes before the middle, so that the middle can lead to it.
    ("who", "the main person: a name, and who they are"),
    ("wants", "the one thing they want in this story. Something that you could see or touch, or see happen"),
    ("because", "why they need it now, and what happens if they do not get it"),
    ("against", "the one thing or person that stands in the way"),
    ("ending", "how it ends: what they do in the end, and whether they get what they wanted"),
    ("thing", "one small object, 1 to 3 words, that they have from the start and that makes exactly this ending possible"),
    ("start", "the beginning: where they are and what they do there, with the {thing} in their hands or close by"),
    ("until", "the one event that makes the trouble begin"),
    ("so", "what they do about it at once"),
    ("but", "what goes wrong because of exactly that"),
    ("then", "what they try next, because of that"),
    ("worse", "how that makes it even worse, so that they nearly give up"),
    ("sees", "what they notice about the {thing}, and what they understand now"),
]
EXAMPLE = {
    "who": "Mara, a baker in a mountain village", "wants": "to bake the bread for her sister's wedding", "because": "the wedding is at noon, and she promised it",
    "against": "a snowstorm that has cut the village off", "ending": "She rises the bread with the old starter and carries it over on her sled. The guests eat it warm.",
    "thing": "her grandmother's jar of sour dough", "start": "Mara feeds the jar of sour dough on the shelf, as she does every night, though nobody has baked with it for years.",
    "until": "In the morning the snow is up to the windows, and the yeast has not been delivered.", "so": "She runs to the shop for yeast.",
    "but": "The shop is closed because of the snow, and while she is gone her oven goes out.", "then": "She burns her two kitchen chairs to get the oven hot again.",
    "worse": "The oven is hot now, but without yeast the dough lies there as flat as a plate, and it is nine o'clock.",
    "sees": "The jar on the shelf has pushed its own lid off. It is alive, and it can lift bread."}
PARTS = [  # Which steps of the plan a part tells, and how much of the story it is.
    (("start", "wants", "because"), 0.2), (("until", "so"), 0.2), (("but", "then"), 0.22), (("worse", "sees"), 0.2), (("ending",), 0.18)]
TRIES, MOST_RULES = 3, 8
# What he goes through when he practises: what it is about, what to look up, and something to try it on.
LESSONS = [
    ("cause and effect", "writing advice therefore but instead of and then story", "a girl who has to bring a cake across a city during a parade"),
    ("a goal that matters", "how to give a character a clear goal in a short story", "a retired bus driver who wants to drive his old route one last time"),
    ("setup and payoff", "setup and payoff in short stories how to plant", "two brothers who are locked in their grandfather's workshop"),
    ("obstacles that grow", "raising the stakes in a short story how to", "a boy who hides a goat in an apartment house"),
    ("an ending that answers the beginning", "how to write a satisfying ending short story", "a mail carrier with a letter that is forty years late"),
    ("beginnings", "how to begin a short story first paragraph in the middle of the action", "a swimmer who loses her ring on the day of the race"),
    ("dialogue", "how to write dialogue that moves the story forward", "a daughter who has to tell her father that she sold his boat"),
    ("showing instead of telling", "show do not tell examples concrete details", "a night guard in a museum who hears music"),
    ("one place, few people", "short story few characters one setting advice", "three strangers in an elevator that has stopped"),
    ("clear order in time", "how to make time clear in a story transitions", "a farmer who has one night to save the harvest"),
    ("characters who decide", "how to write active characters who make choices", "a shy cook who has to replace the chef for one evening"),
    ("cutting what is not needed", "how to cut unnecessary scenes from a story", "a man who builds a ladder to look over his neighbor's wall"),
]


class StoryError(Exception):
    """Something the user should know about."""


def names(text):
    """The names in a text: words with a capital that do not begin a sentence, and no days, months or feasts."""
    return {n for n in re.findall(r"(?<=[a-z,;] )[A-Z][a-z]{2,}", text) if not re.fullmatch(
        r"\w+day|January|February|March|April|May|June|July|August|September|October|November|December|Christmas|Easter|Halloween|English|Mrs|Miss|God", n)}


def capitals(text):
    return set(re.findall(r"\b[A-Z][a-z]{2,}", text))


def body(text):
    """A saved story without the title in its first line."""
    first, _, rest = text.strip().partition("\n")
    return rest.strip() if rest.strip() and len(first) < 90 and not re.search(r"[.!?\"\u201d]$", first.strip()) else text.strip()


def learned(home):
    """The rules that practice has shown to help; see practise()."""
    return craft(home)["rules"][-MOST_RULES:]


def craft(home):
    try:
        known = json.loads((home / "craft.json").read_text(encoding="utf-8"))
        if isinstance(known["rules"], list) and isinstance(known["done"], list):
            return known
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"rules": [], "done": []}


def telling(word):
    return {shorts.stem(w) for w in shorts.bare(word).split() if w not in cartoon.COMMON and len(w) > 2}


class Teller:
    def __init__(self, box, ask):
        self.box, self.ask, self.notes, self.tip = box, ask, [], ""

    def _go_on(self):
        if self.box.stopping.is_set():
            raise RuntimeError("Stopped by the user.")

    def role(self, tip=""):
        """Who he is while he writes: the craft, what practice has taught him, and what the user said about stories."""
        wishes = [f for f in self.box.facts() if re.search(r"\b(stor(y|ies)|tales?|chapters?|writ(e|es|ing)|characters?|endings?)\b", f, re.I)][:8]
        return (f"{ROLE}\n\nWhat you know about stories:\n" + "\n".join(f"- {rule}" for rule in [*CRAFT, *learned(self.box.home), *([tip] if tip else [])])
                + ("\nWhat the user told you to keep to:\n" + "\n".join(f"- {f}" for f in wishes) if wishes else ""))

    def plan(self, idea, before=""):
        """The skeleton. Every step is there because of the one before it."""
        text = {"type": "string", "maxLength": 200}
        fields = {f"{'abcdefghijklm'[n]}_{name}": text for n, (name, _) in enumerate(PLAN)}
        asks = "\n".join(f'- "{field}": {about.format(thing="thing")}' for field, (_, about) in zip(fields, PLAN))
        shown = "\n".join(f"{field}: {EXAMPLE[name]}" for field, (name, _) in zip(fields, PLAN))
        fault, plan = "", {}
        for _ in range(TRIES):
            self._go_on()
            made = self.ask(self.role(self.tip), f"Make the plan of a story. One or two short sentences for each:\n{asks}\n\nSuch a plan, for \"a baker in the snow\":\n{shown}\n\n"
                            f"{before}Now the plan of another story, with other people, things and events: {idea}{fault}", form(**fields), steady=False)
            plan = {field[2:]: " ".join(value.split()) for field, value in made.items()}
            wrong = self.holes(plan, before)
            if not wrong:
                break
            fault = f"\nYour last plan did not hold together: {wrong} Make it again."
        return plan

    def holes(self, plan, before=""):
        """What a program can see is wrong with a plan, or ""."""
        thing = telling(plan["thing"])
        if any(shorts.bare(plan[k]) == shorts.bare(EXAMPLE[k]) for k in ("wants", "thing", "ending")):
            return "It copies the example."
        for part, where in (("start", "at the beginning"), ("sees", "when they understand"),):
            if thing and not thing & telling(plan[part]):
                return f"The {plan['thing']} has to be seen {where}."
        known = capitals(f"{before} " + " ".join(plan[k] for k in ("who", "wants", "because", "against", "start", "until")))
        if late := names(" ".join(plan[k] for k in ("worse", "sees", "ending"))) - known:
            return f"{', '.join(sorted(late))} comes out of nowhere at the end."
        return ""

    def write(self, idea, plan, words, details="", before=""):
        """Part by part. Each one sees the whole plan and everything that is written already."""
        base = f"{before}The story: {idea}\nYour plan:\n" + "\n".join(f"{name}: {plan[name]}" for name, _ in PLAN) + (f"\nTrue details that you may use:\n{details}" if details else "")
        story = []
        for number, (steps, share) in enumerate(PARTS, 1):
            self._go_on()
            self.box.tell(f"3. Writing part {number} of {len(PARTS)}.")
            told = "\n\n".join(story)
            later = next((plan[s] for s in PARTS[number][0]), "") if number < len(PARTS) else ""
            wanted = max(40, round(words * share))
            fault = ""
            for go in range(2):
                made = self.ask(self.role(self.tip), base + (f"\n\nThe story so far:\n{told}\n" if told else "\n") + f"\nNow write part {number} of {len(PARTS)}, about {wanted} words. It tells only this: "
                                + " ".join(plan[s] for s in steps)
                                + (" It goes on right after the last sentence, and it does not repeat anything." if told else " The first sentence puts somebody somewhere, doing something.")
                                + (f" Stop before this happens: {later}" if later else " This is the end: the last sentence is something that can be seen, not a lesson.")
                                + " Past tense. Say why things happen. Short, plain sentences, and let people talk." + fault,
                                form(paragraphs=rows({"type": "string", "maxLength": 700}, 1, 6)), steady=False)
                text = "\n\n".join(" ".join(p.split()) for p in made["paragraphs"] if re.search(r"\w", p))
                if not (wrong := self.slips(text, told, plan)):
                    break
                fault = f"\nYour last try was not good: {wrong}"
            story.append(text)
        return "\n\n".join(story)

    def slips(self, text, told, plan, before=""):
        """What does not fit what is there already, as far as a program can see it."""
        new = names(text) - capitals(f"{before} {told} " + " ".join(plan.values()))
        if told and new:
            return f"{', '.join(sorted(new))} was never introduced. Use only the people who are in the story."
        said = [s for s in shorts.split_script(text) if len(s.split()) > 5]
        if again := next((s for s in said if s in told), None):
            return f'"{again}" was said already.'
        return ""

    # What is true about it

    def details(self, idea):
        """A few true things from the internet, so that the story takes place somewhere real. A story does without them if that fails."""
        if not self.box.online or self.box.private:
            return ""
        self.box.tell("1. Finding out what is true about it.")
        try:
            what = self.ask(ROLE, f"Somebody wants this story: {idea}\nA good writer looks up how the work, the place or the animal in it really is. What would you search the internet for? "
                            "2 to 5 words, without made-up names.", form(search={"type": "string", "maxLength": 60}))["search"]
            for _, address, _ in web.search(what)[1][:3]:
                self._go_on()
                try:
                    _, _, answer = self.box._ask_page(address, f"Name 4 things that somebody would see, hear, touch or do there, for a story about: {what}. Short notes.")
                except web.WebError:
                    continue
                if answer.strip() and NOTHING not in answer.upper():
                    return answer.strip()[:900]
        except (web.WebError, KeyError):
            pass
        return ""

    # Reading it

    def gaps(self, story, plan=None):
        """What a stranger would not understand. He has to show the place in the story that answers each question, and a program looks
        whether that place exists. Asked "is it good?", a small model says yes to everything."""
        found = []
        made = self.ask("You read a story carefully and answer only from what it says.", f"{story}\n\nCopy from the story, word for word, the one sentence that tells:\n"
                        '- "a_wants": what the main person wants.\n- "b_why": why they need it.\n- "c_trouble": what goes wrong.\n- "d_cause": why it goes wrong.\n'
                        '- "e_solves": what they do that settles it in the end.\nWrite NOT TOLD if no sentence tells it.', form(
                            **dict.fromkeys(("a_wants", "b_why", "c_trouble", "d_cause", "e_solves"), {"type": "string", "maxLength": 300})))
        for key, about in (("a_wants", "what the main person wants"), ("b_why", "why they need it"), ("c_trouble", "what goes wrong"),
                           ("d_cause", "why it goes wrong"), ("e_solves", "what settles it in the end")):
            if "NOT TOLD" in made[key].upper() or not shorts.quote(made[key], story):
                found.append(f"The story does not say {about}.")
        return found

    def late(self, story):
        """People who turn up in the last third and were never heard of."""
        said = shorts.split_script(story)
        cut = max(1, len(said) * 2 // 3)
        new = {n for n in names(" ".join(said[cut:])) if n not in " ".join(said[:cut])}
        return [f"{name} turns up near the end and was never introduced." for name in sorted(new)][:2]

    def repair(self, story, faults, wish=""):
        """Writes the paragraphs again where something is missing, and leaves all others as they are."""
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", story) if p.strip()]
        for number, fault in enumerate(faults, 1):
            self._go_on()
            self.box.tell(f"{self.step}. Putting it right: {number} of {len(faults)}.")
            shown = "\n\n".join(f"[{n}] {p}" for n, p in enumerate(paragraphs, 1))
            some = {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": len(paragraphs)}, "minItems": 1, "maxItems": 4 if fault == wish else 1}
            at = self.ask(self.role(self.tip), f"{shown}\n\n" + (f"The user wants this changed: {fault}\nWhich paragraphs have to be written again for that? As few as possible."
                          if fault == wish else f"Something is wrong with this story: {fault}\nIn which paragraph does it belong?"), form(numbers=some))["numbers"]
            for n in sorted({n for n in at if 1 <= n <= len(paragraphs)}):
                self._go_on()
                new = " ".join(self.ask(self.role(self.tip), "\n\n".join(f"[{k}] {p}" for k, p in enumerate(paragraphs, 1)) + f"\n\nWrite paragraph {n} again, so that this is put right: "
                               f"{fault}\nKeep everything else that happens in it, the same people, the same tense and about the same length. It has to lead to the next paragraph.",
                               form(paragraph={"type": "string", "maxLength": 1200}), steady=False)["paragraph"].split())
                new = re.sub(r"^\[\d+\] *", "", new)
                if re.search(r"\w", new) and not any(shorts.bare(new) == shorts.bare(p) for p in paragraphs):
                    paragraphs[n - 1] = new
        return "\n\n".join(paragraphs)

    # The whole way

    step = 4

    def make(self, idea, words, before=""):
        """(title, story). With the story so far, it is the next chapter."""
        known = self.so_far(before) if before else ""
        facts = self.details(idea)
        self.box.tell("2. Planning it.")
        plan = self.plan(idea, known)
        story = self.write(idea, plan, words, facts, known)
        self.box.tell("4. Reading it through.")
        if faults := [*self.gaps(story)[:2], *self.late(story)[:1]]:
            story = self.repair(story, faults)
        title = self.ask(ROLE, f"{story}\n\nGive this {'chapter' if before else 'story'} a title of 2 to 6 words, about something that is in it.", form(title={"type": "string", "maxLength": 60}))["title"]
        return " ".join(title.split()).strip('".') or "A story", story

    def so_far(self, story):
        """What the next chapter has to know."""
        text = {"type": "string", "maxLength": 160}
        made = self.ask("You read a story carefully and answer only from what it says.", f"{shorten(story)}\n\nFill in:\n- \"a_people\": every person: the name, who they are, and what they are "
                        'like.\n- "b_happened": what happened, in order, one short sentence each.\n- "c_now": where everybody is at the end.\n- "d_open": what is not settled yet.',
                        form(a_people=rows(text, 1, 6), b_happened=rows(text, 2, 8), c_now=text, d_open=text))
        return ("This is the next chapter of a story. The same people, and it goes on where the story stopped. Nothing of it may be contradicted.\nPeople: " + "; ".join(made["a_people"])
                + "\nWhat happened: " + " ".join(made["b_happened"]) + f"\nNow: {made['c_now']}\nNot settled yet: {made['d_open']}\nIts last words: {story[-400:]}\n\n")

    def mend(self, text, wish=""):
        """(title, the better story, what was wrong with the old one)."""
        story = body(text)
        title = text.strip().partition("\n")[0].strip() if story != text.strip() else "The story"
        if len(story) > 20000:
            raise StoryError("That is too long to work on at once. Save one chapter in a file of its own.")
        self.step = 3
        self.box.tell("1. Reading it.")
        faults = [wish] if wish else []
        if not wish or re.search(r"coheren|sense|together|confus|logic|better|improve|fix", wish, re.I):
            self.box.tell("2. Finding what does not fit.")
            faults = [*self.gaps(story), *self.late(story)] or faults
        return title, self.repair(story, faults, wish) if faults else story, faults


def shorten(story, most=14000):
    """The middle is what a next chapter can do without."""
    return story if len(story) <= most else f"{story[:most // 3]}\n[...]\n{story[-most * 2 // 3:]}"


def better(ask, one, two):
    """Whether the second story hangs together better. Asked both ways round, because a small model likes whatever stands in one place."""
    def first(a, b):
        return ask("You compare two short stories like a strict editor.", f"STORY A:\n{a}\n\nSTORY B:\n{b}\n\nIn which story does everything happen for a reason that the story tells, "
                   'and does the ending fit the beginning? "a_flaw_of_a" and "b_flaw_of_b": the worst hole in each, in at most 15 words. "c_better": A or B.',
                   form(a_flaw_of_a={"type": "string", "maxLength": 120}, b_flaw_of_b={"type": "string", "maxLength": 120}, c_better=["A", "B"]))["c_better"] == "A"
    return first(two, one) and not first(one, two)


def practise(box, ask, rounds, about=""):
    """He reads advice, writes the same story without and with it, and keeps the advice only if it made the story better."""
    lines = []
    for number in range(1, rounds + 1):
        if box.stopping.is_set():
            break
        known = craft(box.home)
        done = [d["lesson"] for d in known["done"]]
        name, search, idea = min(LESSONS, key=lambda l: done.count(l[0])) if not about else (about, f"how to write stories advice {about}", LESSONS[len(done) % len(LESSONS)][2])
        box.tell(f"Round {number} of {rounds}, {name}: reading about it.")
        tip = advice(box, ask, name, search)
        stories = []
        for go, rule in enumerate(("", tip), 1):
            teller = Teller(box, ask)
            teller.tip, tell, box.tell = rule, box.tell, lambda text: None
            tell(f"Round {number} of {rounds}, {name}: writing {'without' if go == 1 else 'with'} the new rule.")
            try:
                stories.append(teller.write(idea, teller.plan(idea), 250))
            finally:
                box.tell = tell
        box.tell(f"Round {number} of {rounds}, {name}: comparing the two.")
        won = better(ask, *stories)
        known["done"].append({"lesson": name, "rule": tip, "helped": won})
        if won and tip not in known["rules"]:
            known["rules"].append(tip)
        draft = box.home / "craft.tmp"
        draft.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
        draft.replace(box.home / "craft.json")
        lines.append(f"- {name}: \"{tip}\" " + ("made the story better, so it is kept for all later stories." if won else "did not make the story better, so it is not kept."))
    kept = learned(box.home)
    return (f"Practised {len(lines)} round{'s' * (len(lines) != 1)}.\n" + "\n".join(lines) + f"\nRules learned from practice so far: {len(kept)}.\n"
            "Tell the user plainly what helped and what did not.")


def advice(box, ask, name, search):
    """One rule about the craft, from the internet if there is one."""
    read = ""
    if box.online:
        try:
            for _, address, _ in web.search(search)[1][:3]:
                try:
                    _, _, answer = box._ask_page(address, f"What exactly should a writer do about {name}? Give the 3 most useful pieces of advice.")
                except web.WebError:
                    continue
                if answer.strip() and NOTHING not in answer.upper():
                    read = f"This is what a writing teacher says:\n{answer[:1200]}\n\n"
                    break
        except web.WebError:
            pass
    return " ".join(ask(ROLE, f"{read}Write one rule for yourself about {name}: what exactly you will do while you write, in one sentence of at most 25 words. Something that can be "
                        "seen in the finished story.", form(rule={"type": "string", "maxLength": 200}))["rule"].split())
