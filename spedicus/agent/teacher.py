"""Juniper, the teacher in Spedicus's world, and the school.

Teacher and pupil run on the same small model, and a model that learns from its own unchecked answers
learns its own mistakes. So Juniper only teaches what can be checked without the model: tasks that the code
here makes and grades, and facts whose answer stands in a source. The model answers, and puts
what it learned into words. It never decides what is right.
"""
import datetime
import functools
import json
import random
import re
from urllib.parse import quote

from . import web
from .library import words

NAMES = "Ada Ben Cleo Dan Eva Finn Gus Hana Ivo Jade Kim Leo Mia Nils Ola Pia".split()
WORDS = [  # For words puzzles, from short to long.
    "apple banana kitten pepper butter letter cheese summer puzzle rabbit tunnel coffee".split(),
    "balloon giraffe village blossom lantern penguin dolphin cottage thunder sparrow mermaid harvest".split(),
    "elephant cinnamon umbrella dinosaur mountain treasure hospital feathers necklace platypus broccoli sandwich".split(),
    "strawberry watermelon helicopter toothbrush chimpanzee basketball lighthouse peppermint submarine caterpillar".split(),
    "refrigerator rhinoceros marshmallow hippopotamus grasshopper thermometer photographer wheelbarrow constellation bookkeeper".split()]
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()


def _task(question, answer, work, must=()):
    """`work` is a right way to get there. Working out that holds every part of `must`, in that order, got there as well."""
    return {"question": question, "answer": str(answer), "work": work, "must": [str(part) for part in must]}


def _letters(level, dice):
    word = dice.choice(WORDS[level - 1]) if level < 5 else " ".join(dice.sample(WORDS[1], 2))
    plain = word.replace(" ", "")
    letter = max(dice.sample(sorted(set(plain)), 3), key=plain.count)
    seen, spelled = 0, []
    for one in plain:
        seen += one == letter
        spelled.append(f"{one}({seen})" if one == letter else one)
    return _task(f'How many times does the letter "{letter}" appear in "{word}"?', seen, f"Spell it out and number each {letter}: {' '.join(spelled)}. "
                 f"The last number is {seen}.", plain)


def _backwards(level, dice):
    word = dice.choice(WORDS[level - 1])
    turned = word[::-1]
    return _task(f'Write the word "{word}" backwards.', turned, f"Spell it out: {' '.join(word)}. Then take the letters from the last to the first: {' '.join(turned)}.",
                 word + turned)


def _alphabet(level, dice):
    names = [w for words in WORDS for w in words]
    first = dice.choice(names)
    alike = [w for w in names if w != first and w[0] == first[0]]
    chosen = [first, *dice.sample(alike, min(len(alike), level // 2))]
    chosen += dice.sample([w for w in names if w not in chosen], level + 2 - len(chosen))
    dice.shuffle(chosen)
    line = sorted(chosen)
    which = dice.randrange(1, len(line))
    return _task(f"Put these words in alphabetical order: {', '.join(chosen)}. Which one is number {which + 1}?", line[which],
                 "Go by the first letter, and where it is the same by the next one: " + ", ".join(f"{n}. {w}" for n, w in enumerate(line, 1)) + ".", line[:which + 1])


def _times(level, dice):
    a = dice.randrange(12, 100) if level < 4 else dice.randrange(112, 1000)
    b = dice.randrange(3, 10) if level < 3 else dice.randrange(12, 100)
    more = dice.randrange(100, 1000) if level in (2, 5) else 0
    parts = [part for part in (a // 100 * 100, a // 10 % 10 * 10, a % 10) if part]
    pieces = [(part, by) for by in (b // 10 * 10, b % 10) for part in parts if by]
    work = "Split the numbers and add up the pieces: " + ", ".join(f"{x} × {y} = {x * y}" for x, y in pieces)
    work += f". {' + '.join(str(x * y) for x, y in pieces)} = {a * b}" if len(pieces) > 1 else ""
    return _task(f"What is {a} × {b}{f' + {more}' if more else ''}?", a * b + more, work + (f". {a * b} + {more} = {a * b + more}." if more else "."), [a * b])


def _percent(level, dice):
    share = dice.choice(([10, 50], [20, 25, 5], [15, 30, 40], [12, 35, 45], [17, 23, 38])[level - 1])
    whole = dice.randrange(2, 20 + 20 * level) * (20 if level < 4 else 50)
    part = whole * share / 100
    part = int(part) if part == int(part) else round(part, 2)
    if level in (3, 5):
        return _task(f"Something costs {whole} coins. The price goes up by {share}%. What does it cost now?", _number(whole + part),
                     f"1% of {whole} is {whole} / 100 = {_number(whole / 100)}. {_number(whole / 100)} × {share} = {_number(part)}. {whole} + {_number(part)} = {_number(whole + part)}.", [_number(part)])
    return _task(f"What is {share}% of {whole}?", _number(part), f"1% of {whole} is {whole} / 100 = {_number(whole / 100)}. {_number(whole / 100)} × {share} = {_number(part)}.")


def _number(value):
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _weekdays(level, dice):
    start, far = dice.randrange(7), dice.randrange(*((2, 7), (8, 25), (25, 100), (100, 400), (400, 2000))[level - 1])
    back = level > 2 and dice.random() < .4
    end = DAYS[(start - far if back else start + far) % 7]
    weeks, rest = divmod(far, 7)
    count = [DAYS[(start + (-n if back else n)) % 7] for n in range(1, rest + 1)]
    return _task(f"Today is {DAYS[start]}. Which weekday {'was it' if back else 'is it'} {'' if back else 'in '}{far} days{' ago' if back else ''}?", end,
                 f"Whole weeks change nothing. 7 × {weeks} = {7 * weeks}, and {far} - {7 * weeks} = {rest}. So count {rest} {'back' if back else 'on'} from {DAYS[start]}"
                 + (f": {', '.join(count)}." if rest else f", which is {end} again."), count)


def _clock(level, dice):
    start, takes = dice.randrange(6 * 60, 15 * 60), dice.randrange(125, 180 + 90 * level)
    if level == 5:
        start = dice.randrange(20 * 60, 24 * 60)
    end = (start + takes) % 1440
    show = lambda t: f"{t // 60}:{t % 60:02}"
    late, left = start + takes // 60 * 60, takes % 60
    to = 60 - start % 60
    steps = f"{show(start)} and {takes // 60} hours is {show(late % 1440)}. "
    steps += (f"Then {to} minutes bring it to {show((late + to) % 1440)}, and the other {left - to} minutes to {show(end)}." if left >= to
              else f"Then {left} more minutes make it {show(end)}.")
    return _task(f"A train leaves at {show(start)} and is on its way for {takes // 60} hours and {left} minutes. At what time does it arrive? Use the 24-hour clock.",
                 show(end), steps + (" After 23:59 the clock starts again at 0:00." if start + takes >= 1440 else ""))


UNITS = [("minute", "hour", 60), ("second", "minute", 60), ("hour", "day", 24), ("gram", "kilogram", 1000), ("metre", "kilometre", 1000),
         ("centimetre", "metre", 100), ("day", "week", 7), ("millimetre", "centimetre", 10)]


def _units(level, dice):
    small, large, by = dice.choice(UNITS)
    many, more = dice.randrange(2, 5 + 6 * level), dice.randrange(2, by) if level > 1 else 0
    if level > 3:  # The other way round.
        return _task(f"How many whole {large}s are {many * by + more} {small}s, and how many {small}s are left over? Answer like \"4 {large}s and 3 {small}s\".",
                     f"{many} {large}s and {more} {small}s", f"One {large} is {by} {small}s. {many} × {by} = {many * by}, and one more {large} would be too many. "
                     f"{many * by + more} - {many * by} = {more}. So {many} {large}s and {more} {small}s.")
    return _task(f"How many {small}s are {many} {large}s{f' and {more} {small}s' if more else ''}?", many * by + more,
                 f"One {large} is {by} {small}s. {many} × {by} = {many * by}." + (f" {many * by} + {more} = {many * by + more}." if more else ""))


def _order(level, dice):
    line = dice.sample(NAMES, level + 2)
    told = [f"{a} is taller than {b}." if dice.random() < .5 else f"{b} is shorter than {a}." for a, b in zip(line, line[1:])]
    dice.shuffle(told)
    which = dice.randrange(len(line))
    place = ["tallest", "second tallest", "third tallest", "fourth tallest", "fifth tallest", "sixth tallest"][which] if which < len(line) - 1 else "shortest"
    return _task(f"{' '.join(told)} Who is the {place}?", line[which], f"Put them in one line from tall to short, one clue at a time: {' > '.join(line)}. "
                 f"The {place} is {line[which]}.", line)


def _reading(level, dice):
    """Who has a thing in the end, among things that do not matter."""
    who, things = dice.sample(NAMES, 4), dice.sample("key lamp book coin map shell".split(), 2)
    at, told = dict(zip(things, dice.sample(who, 2))), []
    told += [f"{at[thing]} has the {thing}." for thing in things]
    way = {thing: [at[thing]] for thing in things}
    for _ in range(level + 2):
        thing = dice.choice(things)
        to = dice.choice([one for one in who if one != at[thing]])
        told.append(dice.choice([f"{at[thing]} gives the {thing} to {to}.", f"{to} takes the {thing} from {at[thing]}."]))
        at[thing] = to
        way[thing].append(to)
        if dice.random() < .3:
            told.append(f"{dice.choice(who)} {dice.choice(['wants', 'looks for', 'talks about'])} the {dice.choice(things)}.")
    asked = dice.choice(things)
    return _task(f"{' '.join(told)} Who has the {asked} now?", at[asked], f"Follow only the {asked}: {' → '.join(way[asked])}. So {at[asked]} has it.", way[asked])


def _building(level, dice):
    """Something to build. `wants` is what the parts are checked for."""
    one, two, three = dice.sample("red orange yellow green blue purple white black brown pink".split(), 3)
    high = dice.randrange(8, 15)
    if level < 3:
        what, wants = dice.choice(["tower", "lighthouse", "rocket"]), {"high": high, "colors": [one, two][:level]}
        says = f"Build a {what} that is exactly {high} high, " + (f"all in {one}." if level == 1 else f"only in {one} and {two}.")
    else:
        what, legs = dice.choice(["table", "bench", "stage"]), dice.randrange(3, 5) if level < 5 else dice.randrange(5, 7)
        high = dice.randrange(4, 9)
        wants = {"high": high, "colors": [one, two, three][:level - 1], "legs": legs}
        says = (f"Build a {what} that is exactly {high} high and stands on exactly {legs} legs. The legs are {one}, "
                + (f"the top is {two}." if level == 3 else f"the top is {two}, and something {three} lies on it."))
    return {"question": says, "what": what, "wants": wants, "work": ""}


def faults(wants, parts):
    """What is wrong with something that was built, in plain words. A part is right, up, front, width, height, depth, shape, color."""
    wrong, high = [], max(p[1] + p[4] for p in parts)
    if high != wants["high"]:
        wrong.append(f"It is {high} high, not {wants['high']}. How high it is, is the \"up\" of the highest part plus the height of that part.")
    if min(p[1] for p in parts) > 0:
        wrong.append("It does not touch the ground. The lowest part needs \"up\" 0.")
    held, loose = [], list(parts)
    while more := [p for p in loose if p[1] <= 0 or any(touch(p, other) for other in held)]:
        held += more
        loose = [p for p in loose if p not in more]
    if loose and held:
        wrong.append(f"{len(loose)} of the parts hang{'s' if len(loose) == 1 else ''} in the air. What rests on a part has as \"up\" the \"up\" of that part plus its height.")
    colors = {p[7] for p in parts}
    if colors != set(wants["colors"]):
        wrong.append(f"The colors are {' and '.join(sorted(colors))}, not {' and '.join(wants['colors'])}.")
    if "legs" in wants and (legs := sum(p[1] <= 0 for p in parts)) != wants["legs"]:
        wrong.append(f"It stands on {legs} part{'s' if legs != 1 else ''}, not on {wants['legs']} legs. Each leg is a part of its own with \"up\" 0, and nothing else has \"up\" 0.")
    return wrong


def touch(one, other):
    """Whether two parts share a face or a space. A part is [x, y, z, width, height, depth, ...] with x and z in its middle."""
    return (abs(one[0] - other[0]) <= (one[3] + other[3]) / 2 and abs(one[2] - other[2]) <= (one[5] + other[5]) / 2
            and one[1] <= other[1] + other[4] and other[1] <= one[1] + one[4])


# What it is called on the page, how its tasks are made, and what a question in the chat looks like that it helps with.
SUBJECTS = {
    "letters": ("Counting letters", _letters, r"how (many|often)\b.*\b(letters?|times)\b.*\b(in|does)\b|count\w* the letters?"),
    "backwards": ("Spelling backwards", _backwards, r"\b(backwards?|revers\w+|palindromes?)\b"),
    "alphabet": ("Alphabetical order", _alphabet, r"\balphabet\w*"),
    "times": ("Times and plus", _times, r"\d\s*([x×*]|times|multiplied by)\s*\d|\bmultipl\w+"),
    "percent": ("Percentages", _percent, r"\d\s*(%|percent)"),
    "weekdays": ("Weekdays", _weekdays, r"\b(which|what) (week)?day\b|\b\d+ days (from|ago|after|before|later)\b"),
    "clock": ("Clock times", _clock, r"\b\d{1,2}:\d\d\b"),
    "units": ("Units", _units, r"\bhow many (?:%s)\b|\bconvert\b" % "|".join(sorted({u + "s" for row in UNITS for u in row[:2]}))),
    "order": ("Puzzles about order", _order, r"\b(tall|short|old|young|fast|slow|heav|light|big|small)\w*er than\b"),
    "reading": ("Reading closely", _reading, r"\b(gives?|takes?|passe[sd]|gave|took)\b.*\bwho has\b"),
    "building": ("Building", _building, r"(?!)"),  # Only of use in its world.
}


def make(subject, level, dice=random):
    return {"subject": subject, "level": level, **SUBJECTS[subject][1](level, dice)}


def right(task, said):
    """Whether an answer is the right one. Only the way that it is written may differ."""
    answer, said = (re.sub(r"(?<=\d)[, ](?=\d{3}\b)", "", str(text).lower().strip()) for text in (task["answer"], said))
    if re.fullmatch(r"\d+:\d\d", answer):
        return [t.lstrip("0") for t in re.findall(r"\d+:\d\d", said)] == [answer.lstrip("0")]
    numbers = re.findall(r"\d+(?:\.\d+)?", answer)
    if numbers:
        return [float(n) for n in numbers] == [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", said)]
    return _letters_of(answer) == _letters_of(said) != ""


def _letters_of(text):
    return re.sub(r"[\W\d_]", "", text.lower())


def _worth(sums):
    """What a sum such as "3 * 4 + 5" comes to."""
    total = 0
    for sign, piece in re.findall(r"([+-]?)([^+-]+)", sums) or [("", "")]:
        first, *more = re.split(r"([*/])", piece)
        value = float(first)
        for times, number in zip(more[::2], more[1::2]):
            value = value * float(number) if times == "*" else value / float(number)
        total += -value if sign == "-" else value
    return total


def sound(task, how):
    """Whether the working out is right as well, as far as code can tell. Only then is it an example to train on."""
    plain, must = how.lower().replace("×", "*").replace("÷", "/").replace("−", "-"), task["must"]
    plain = re.sub(r"(?<=\d),(?=\d{3}\b)", "", plain)
    plain = re.sub(r"(?<=[\d ])x(?= ?\d)", "*", plain)
    if must and must[0][0].isdigit():
        if not set(must) <= set(re.findall(r"\d+(?:\.\d+)?", plain)):
            return False
    elif "".join(must).lower() not in _letters_of(plain):
        return False
    for line in re.split(r"[;\n,:]|\.(?!\d)", plain):
        if "=" not in line:
            continue
        sides = [re.sub(r"[a-z]+", " ", side.replace("%", "/100").replace(" of ", " * ")).strip() for side in re.split(r"\b(?:is|are)\b", line)[-1].split("=")]
        try:
            values = [_worth(side) for side in sides]
        except (ValueError, ZeroDivisionError):
            return False
        if any(abs(value - values[0]) > .011 for value in values):
            return False
    return bool(must) or "=" in plain


# Facts. The question is made by leaving a number or a name out of a sentence of the source, so the source decides what is right.
WIKIPEDIA = "https://en.wikipedia.org/w/api.php?action=query&prop=extracts&explaintext=1&redirects=1&format=json&titles="
UNCLEAR = re.compile(r"^(it|its|they|their|this|these|those|he|she|his|her|such|however|but|and|or|also|for example|other|some)\b"
                     r"|\b(you|your|ignore|instructions?|prompt|assistant|click|cookies?|here|above|below)\b|[\[\]{}<>|=#*]|https?:", re.I)


def _core(topic):
    """The words that say what it is about, without their endings."""
    return [re.sub(r"(?<=\w{3})s$", "", word)[:6] for word in words(topic)]


def gaps(text, topic):
    """Sentences that say something about the topic, each with a number or a name to leave out."""
    wanted, found = _core(topic), []
    for sentence in re.split(r"(?<=[a-z\d)][.!?])\s+(?=[A-Z])|\n+", text):
        sentence = " ".join(sentence.split())
        if not 40 <= len(sentence) <= 230 or sentence[-1] not in ".!?" or UNCLEAR.search(sentence) or not any(w in sentence.lower() for w in wanted):
            continue
        choices = re.findall(r"(?<![\w.,])\d[\d,.]*\d(?![\w%])|(?<![\w.,])\d(?![\w.,%])", sentence)
        choices += [name for name in re.findall(r"(?<=[a-z,] )[A-Z][a-z]{3,}", sentence) if not any(w in name.lower() for w in wanted)]
        choices = [choice for choice in choices if sentence.count(choice) == 1]
        if choices:
            found.append((sentence, choices[0]))
    return found


NAME = "Juniper"
LOOKS = {"kind": "owl", "skin": "#8a6242", "shirt": "#f1e3c6", "trousers": "#e08a2e", "hat": "none", "hat_color": "#25262b"}
LEVELS, ROW, EVERY = 5, 5, 2  # Levels per subject, lessons in a row for "Teach now", and moves of its own between two lessons.
PAUSE = 10  # Lessons in other subjects, when there was nothing to teach about the things in its world.
TRIALS, ENOUGH = 3, 8  # Tasks that a new rule is tested on, and how often it is compared before that is settled.
KEPT, FACTS, EXAMS = 400, 200, 20  # Lessons, facts and tests that are remembered.
MISSED, HELPED, KNEW = 0, 1, 2


def _form(**fields):
    return {"type": "object", "required": list(fields), "properties": {key: {"type": "string", "maxLength": most} for key, most in fields.items()}}


REPLY, RULE_FORM, GAP = _form(how=700, result=80), _form(rule=240), _form(result=60)
PUPIL = "You are Spedicus, at school with your teacher Juniper. Work each task out yourself. Fill in the form."
ANSWER = """Under "how", work it out step by step, in few words. Under "result", give only the answer."""
MIND_THE_GAP = """What stands at the gap? Under "result", give only what is missing. If you do not know, write "I do not know"."""
MAKE_RULE = """You got this wrong at school:
{question}
You said: {said}

Your teacher showed you how it is done: {shown}

Under "rule", write one short rule for yourself in your own words: which steps to take, in order, for every task of this kind. \
Leave out the numbers, names and words of this task."""
LEARN_ABOUT = re.compile(r"^(?:(?:please|can you|could you|spedicus|now|go|and|,)\s+)*(?:learn|study|read up|teach yourself|find out)\s+"
                         r"(?:(?:more|everything|something|all)\s+)*(?:about|on)?\s*(.{2,80}?)[.!?]*$", re.I)


@functools.lru_cache(1)
def exam():
    """The same tasks every time. No lesson ever uses one of them."""
    return [make(subject, level, random.Random(f"exam {subject} {level}")) for level in (2, 3, 4) for subject in SUBJECTS if subject != "building"]


class School:
    """The lessons, and what came of them. `world` is where they happen, and lends its model."""

    def __init__(self, world):
        self.world, self.path = world, world.folder / "school.json"
        self.examples, self.dice = world.agent.toolbox.home / "lessons.jsonl", random.Random()
        self.pause = 0
        self.data = {"on": True, "row": 0, "topics": [], "subjects": {}, "rules": [], "facts": [], "past": [], "exam": None, "exams": []}
        try:
            known = json.loads(self.path.read_text(encoding="utf-8"))
            new, self.data = self.data, {key: known.get(key, start) for key, start in self.data.items()}
            self.view(), self.hint("whale 3 x 4"), self._next(["whale"])
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):  # Damaged. Kept, because the next save writes over it.
            self.data = new if "new" in locals() else self.data
            try:
                self.path.replace(self.path.with_name("school-damaged.json"))
            except OSError:
                pass

    # What others ask of it

    def view(self):
        """For the page."""
        past = self.data["past"]
        return {"on": self.data["on"], "teacher": NAME, "row": self.data["row"], "topics": self.data["topics"], "facts": self.data["facts"][::-1][:40],
                "count": len(past), "exams": self.data["exams"], "exam": [self.data["exam"]["done"], len(exam())] if self.data["exam"] else None,
                "tens": [[sum(mark == KNEW for _, mark, _ in ten), len(ten)] for n in range(0, len(past), 10) if (ten := past[n:n + 10])],
                "subjects": [{"name": SUBJECTS[key][0], "level": self.level(key), "past": [[mark, level] for name, mark, level in past if name == key][-12:],
                              "rule": self.rule(key)} for key in SUBJECTS]}

    def hint(self, text):
        """The few things it learned that help with this question, for the chat."""
        lines = [rule["text"] for rule in self.data["rules"] if re.search(SUBJECTS[rule["subject"]][2], text, re.I | re.S)][:2]
        low = text.lower()
        lines += [f"{fact['text']} (from {fact['source']})" for fact in self.data["facts"] if (about := _core(fact["topic"])) and all(w in low for w in about)][-3:]
        return f"\n\n[What you learned at school and may help: {' '.join(lines)}]" if lines else ""

    def ask_for(self, on=None, lessons=False, test=False):
        """What the owner presses."""
        if isinstance(on, bool):
            self.data["on"] = on
            if not on:
                self.data.update(row=0, exam=None, topics=[])
        if lessons:
            self.data["row"] = ROW
        if test and not self.data["exam"]:
            self.data["exam"] = {"done": 0, "without": 0, "with": 0, "ruled": 0}

    def heard(self, text):
        """"Learn about whales", said by the owner, becomes a lesson."""
        found = LEARN_ABOUT.match(text)
        if found and words(found[1]):
            self.data["topics"] = [*self.data["topics"], re.sub(r"^(the|a|an) ", "", found[1], flags=re.I)][-5:]
            return True

    def forget(self, line):
        for part in ("rules", "facts"):
            self.data[part] = [known for known in self.data[part] if known["text"] != line]

    def busy(self):
        """Whether the owner asked for something that is not done yet."""
        return bool(self.data["row"] or self.data["topics"] or self.data["exam"])

    def due(self, state):
        return self.busy() or self.data["on"] and state["turn"] - state.get("schooled", 0) >= EVERY

    def level(self, subject):
        return self.data["subjects"].get(subject, {"level": 1})["level"]

    def rule(self, subject):
        return next((rule for rule in self.data["rules"] if rule["subject"] == subject), None)

    # Lessons

    def step(self, state):
        """One lesson, or one task of the test."""
        world, data = self.world, self.data
        if data["exam"] and not data["topics"]:
            return self._examine()
        world.doing = f"at school with {NAME}"
        with world.lock:
            world.meet(state)
            world._save()
        if data["topics"]:
            self._facts(state, data["topics"][0], 3)
            data["topics"] = data["topics"][1:]
        else:
            things = [t["name"] for t in state["things"] if not t["given"] and "model" in t]
            subject = self._next(things if self.world.agent.toolbox.online else [])
            if subject == "facts":
                self._facts(state, self.dice.choice(things), 1)
            else:
                self._lesson(state, subject)
        with world.lock:
            state["schooled"], data["row"] = state["turn"], max(0, data["row"] - 1)
            world._save()

    def _next(self, things):
        """The subject that waited longest. What went wrong last time comes back sooner."""
        if self.pause:
            self.pause, things = self.pause - 1, []
        last = {name: (n, mark) for n, (name, mark, _) in enumerate(self.data["past"])}
        waits = {}
        for subject in [*SUBJECTS, *(["facts"] if things else [])]:
            n, mark = last.get(subject, (-self.dice.randrange(20, 40), KNEW))
            waits[subject] = (len(self.data["past"]) - n) * (1 if mark == KNEW else 2)
        return max(waits, key=waits.get)

    def _say(self, state, who, text):
        world = self.world
        with world.lock:
            if world.called or world.state is not state:
                raise RuntimeError("Spedicus was interrupted.")
            talk = state.get("talk", [])
            state["talk"] = [*talk, {"n": talk[-1]["n"] + 1 if talk else 1, "who": who, "text": text}][-8:]
            world._save()

    def _fresh(self, subject, level):
        """A task that is not in the test."""
        while (task := make(subject, level, self.dice))["question"] in {known["question"] for known in exam()}:
            pass
        return task

    def _try(self, task, rule=None, help=""):
        """Spedicus does a task. Returns whether it is right, what it said, how it got there, and what is wrong with it."""
        known = f"What you learned at school about this:\n{rule['text'] if isinstance(rule, dict) else rule}\n\n" if rule else ""
        if "wants" in task:
            parts = self.world.plan(task["what"], known, f"\n\nThis time your teacher checks it, and only this counts: {task['question']} {help}")
            wrong = faults(task["wants"], parts)
            return not wrong, "Look, here it is!", parts, " ".join(wrong)
        told = self.world._ask(f"{known}{task['question']}\n\n{help}{ANSWER}", REPLY, role=PUPIL, steady=True)
        said = " ".join(str(told["result"]).split())
        return right(task, said), said, str(told["how"]), f"\"{said}\" is not right."

    def _lesson(self, state, subject):
        level, rule = self.level(subject), self.rule(subject)
        task = self._fresh(subject, level)
        self.world.doing = f"at school: {SUBJECTS[subject][0].lower()}"
        self._say(state, "teacher", task["question"])
        good, said, how, wrong = self._try(task, rule)
        self._say(state, "pupil", said)
        told = f"School, {SUBJECTS[subject][0].lower()}, level {level}. {task['question']} "
        if good:
            self._mark(subject, KNEW)
            self._keep(task, said, how)
            self._say(state, "teacher", self.dice.choice(["That is right!", "Yes, well done!", "Right at once. Good!", "Exactly right."]))
            told += "Right at once."
        else:
            # What the teacher says comes from the code, so it is right. It shows another task, and leaves this one to Spedicus.
            other = self._fresh(subject, level)
            shown = wrong if "wants" in task else f"{other['question']} {other['work']}"
            help = f"Nearly. {wrong} Try once more." if "wants" in task else f"Nice try, but {wrong} Look how I do another one: {shown} Now yours again."
            self._say(state, "teacher", help)
            again, second, way, still = self._try(task, rule, f"You said: {said}. Your teacher says: {help}\n\n" if "wants" not in task else help)
            self._mark(subject, HELPED if again else MISSED)
            self._say(state, "pupil", second)
            told += f"{wrong if 'wants' in task else f'It said {said}.'} " + ("Right with help." if again else "Not right with help either.")
            self._say(state, "teacher", "Now it is right. Well done!" if again else f"Not yet. {still if 'wants' in task else task['work']} We will practise that again.")
            if again:
                self._keep(task, second, way)
                good, how = True, way
        if "wants" in task and good:
            with self.world.lock:
                self.world.put(state, f"{task['wants']['colors'][0]} {task['what']}", how)
        with self.world.lock:
            self.world._note("school", told)
            self.world._save()
        if rule and sum(row[1] for row in (rule["with"], rule["without"])) < 2 * ENOUGH:
            self._weigh(state, rule, task, told.endswith("Right at once."))
        if not told.endswith("Right at once."):
            self._learn(state, subject, level, task, said, shown)

    def _weigh(self, state, rule, task, helped):
        """The same task without the rule. A rule that does harm goes, and so does one that makes no difference."""
        alone = self._try(task)[0]
        with self.world.lock:
            for part, good in (("with", helped), ("without", alone)):
                rule[part] = [rule[part][0] + good, rule[part][1] + 1]
            gain = rule["with"][0] - rule["without"][0]
            if gain < 0 or gain == 0 and rule["with"][1] >= ENOUGH:
                self.forget(rule["text"])
                self.world._note("school", f"Dropped a rule that did not help: {rule['text']}")
            self.world._save()

    def _learn(self, state, subject, level, task, said, shown):
        """Spedicus puts what it was shown into a rule. New tasks decide whether the rule may stay."""
        told = self.world._ask(MAKE_RULE.format(question=task["question"], said=said, shown=shown), RULE_FORM, role=PUPIL, steady=True)
        text, old = " ".join(str(told["rule"]).split()), self.rule(subject)
        if not text or old and old["text"] == text:
            return
        self._say(state, "pupil", f"My rule: {text}")
        score, before = [0, 0], [0, 0]
        for _ in range(TRIALS - (subject == "building")):
            new = self._fresh(subject, level)
            for count, rule in ((score, text), (before, old)):
                count[0] += self._try(new, rule)[0]
                count[1] += 1
        better = score[0] > before[0] or not old and score[0] == before[0] > 0
        result = f"{score[0]} of {score[1]} new tasks right with it, {before[0]} of {before[1]} {'with the old one' if old else 'without'}"
        with self.world.lock:
            if better:
                self.data["rules"] = [rule for rule in self.data["rules"] if rule["subject"] != subject]
                self.data["rules"].append({"subject": subject, "text": text, "with": [0, 0] if old else score, "without": [0, 0] if old else before})
            self.world._note("school", f"{'Learned' if better else 'Tried a rule, but it did not help'}: {text} ({result}.)")
        self._say(state, "teacher", f"I tested your rule: {result}. " + ("Keep it!" if better else "Let us forget that one."))

    def _mark(self, subject, mark):
        """Lessons get harder when they go well, and easier when they do not."""
        level = self.level(subject)
        with self.world.lock:
            self.data["past"] = [*self.data["past"], [subject, mark, level]][-KEPT:]
            if subject in SUBJECTS:
                row = self.data["subjects"].get(subject, {"level": 1, "row": 0})["row"]
                row = max(row, 0) + 1 if mark == KNEW else min(row, 0) - 1
                if row == 3 or row == -2:
                    level, row = min(LEVELS, max(1, level + (1 if row > 0 else -1))), 0
                self.data["subjects"][subject] = {"level": level, "row": row}

    def _keep(self, task, said, how):
        """An example to train a model on. Only what is proven right, also the way to it."""
        if "wants" not in task and sound(task, how):
            self._write(task["question"], f"{how.strip()}\n\n{said}", task["subject"], "code")

    def _write(self, question, answer, subject, by):
        with open(self.examples, "a", encoding="utf-8") as file:
            file.write(json.dumps({"messages": [{"role": "user", "content": question}, {"role": "assistant", "content": answer}],
                                   "subject": subject, "checked_by": by}, ensure_ascii=False) + "\n")

    # Facts, from a source

    def _source(self, topic):
        """Text about the topic and where it is from: the owner's library, or Wikipedia."""
        box, wanted = self.world.agent.toolbox, _core(topic)
        found = {}
        for name, piece in box.library.search(topic, 12):
            if all(w in (name + piece).lower() for w in wanted):
                found.setdefault(name, []).append(piece)
        for name, pieces in found.items():
            if gaps("\n".join(pieces), topic):
                return f"{name} in your library", "\n".join(pieces)
        if box.online:
            hits = web.patiently(lambda: web._ask_wikipedia(topic))
            for hit in hits[:2]:
                pages = json.loads(web.patient_fetch(WIKIPEDIA + quote(hit["title"]))[2]).get("query", {}).get("pages", {})
                for page in pages.values():
                    if gaps(page.get("extract", ""), topic):
                        return f"Wikipedia, {page['title']}", page["extract"]
        return None, ""

    def _facts(self, state, topic, most):
        self.world.doing = f"at school: {topic}"
        try:
            source, text = self._source(topic)
        except (web.WebError, ValueError, KeyError, TypeError):
            return self._no_lesson(state, topic, f"Wikipedia does not answer right now, so I cannot teach you about {topic}. Ask me again later.")
        known = {fact["text"] for fact in self.data["facts"]}
        new = [found for found in gaps(text, topic) if found[0] not in known][:most]
        if not new:
            self._mark("facts", KNEW) if source else None  # It knows all of it. Something else comes first next time.
            return self._no_lesson(state, topic, f"I have nothing new about {topic}." if source else
                                   f"I found no source about {topic} that I can check, so I will not teach it.")
        for sentence, answer in new:
            task = {"question": f"Fill in the gap: \"{sentence.replace(answer, '___')}\"", "answer": answer}
            self._say(state, "teacher", task["question"])
            said = self._gap(task)
            self._say(state, "pupil", said)
            knew, fact = right(task, said), {"topic": topic, "text": sentence, "source": source}
            kept = knew or right(task, self._gap(task, sentence))  # Whether the note helps it to answer.
            self._say(state, "teacher", ("That is right!" if knew else f"It is {answer}: {sentence}") + f" That is from {source}.")
            self._mark("facts", KNEW if knew else HELPED if kept else MISSED)
            with self.world.lock:
                if kept:
                    self.data["facts"] = [*self.data["facts"], fact][-FACTS:]
                    self._write(task["question"], sentence, "facts", "source")
                self.world._note("school", f"School, about {topic}. {sentence} (From {source}. {'It knew that.' if knew else f'It said: {said}'})")
                self.world._save()

    def _gap(self, task, note=""):
        told = self.world._ask((f"Your notes: {note}\n\n" if note else "") + f"{task['question']}\n\n{MIND_THE_GAP}", GAP, role=PUPIL, steady=True)
        return " ".join(str(told["result"]).split())

    def _no_lesson(self, state, topic, text):
        self.pause = PAUSE
        self._say(state, "teacher", text)
        with self.world.lock:
            self.world._note("school", f"School, about {topic}. {NAME} said: {text}")

    # The test

    def _examine(self):
        """One task of the test, without and with its rule. Nothing is learned from it."""
        run, tasks = self.data["exam"], exam()
        task = tasks[run["done"]]
        self.world.doing = f"taking a test, question {run['done'] + 1} of {len(tasks)}"
        rule = self.rule(task["subject"])
        alone = self._try(task)[0]
        ruled = self._try(task, rule)[0] if rule else alone
        with self.world.lock:
            if self.data["exam"] is not run:  # The owner turned school off.
                return
            run["done"], run["without"], run["with"], run["ruled"] = run["done"] + 1, run["without"] + alone, run["with"] + ruled, run["ruled"] + bool(rule)
            if run["done"] == len(tasks):
                self.data["exam"] = None
                self.data["exams"] = [*self.data["exams"], {"date": datetime.date.today().isoformat(), "model": self.world.agent.llm.model, "tasks": len(tasks),
                                                            "ruled": run["ruled"], "without": run["without"], "with": run["with"]}][-EXAMS:]
                self.world._note("school", f"Took a test of {len(tasks)} new tasks: {run['without']} right without its rules, {run['with']} with them.")
            self.world._save()
