"""An assembly line for short vertical videos: TikTok, Reels and YouTube Shorts.

Each station does one job and hands its work to the next:
research, write, check, speak, find pictures, edit, inspect, pack.
The model writes and judges. Everything that must be exact is ordinary code.
"""
import copy
import html
import json
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode

from . import addons, art, paint, sound, web
from .library import relevant, words

WIDE, HIGH, RATE = 1080, 1920, 30
GAP = 0.18  # Seconds of quiet after each line.
MOST = 90  # Seconds a video may last.
FILMS = (".mp4", ".mov", ".webm", ".mkv")
STILLS = (".jpg", ".jpeg", ".png", ".webp")
COMMONS = "https://commons.wikimedia.org/w/api.php?"
# Licences that allow use in any video, if the maker is named where that is asked.
FREE = re.compile(r"^(public domain|pd\b.*|cc0.*|cc[ -]by[ -]\d(\.\d)?( [a-z]{2,3})?)$", re.I)
COLORS = [("0x1b1035", "0x6d2e8f"), ("0x06283d", "0x1f8a8c"), ("0x3a0d12", "0xc0502e"), ("0x0d2b1d", "0x4c9a5b")]

# Ollama has forms filled in by alphabet, so the names put the source before the line, and reasons before a verdict.
SCRIPT = {"type": "object", "required": ["hashtags", "lines", "post", "title"], "properties": {
    "title": {"type": "string"}, "post": {"type": "string"},
    "hashtags": {"type": "array", "items": {"type": "string"}, "maxItems": 5},
    "lines": {"type": "array", "minItems": 3, "maxItems": 14, "items": {
        "type": "object", "required": ["fact", "say", "show"], "properties": {
            "fact": {"type": "string"}, "say": {"type": "string"}, "show": {"type": "string"}}}}}}
SHOTS = {"type": "object", "required": ["title", "show", "caption", "hashtags"], "properties": {
    "title": {"type": "string"}, "caption": {"type": "string"},
    "hashtags": {"type": "array", "items": {"type": "string"}, "maxItems": 5},
    "show": {"type": "array", "items": {"type": "string"}}}}
CLAIM = {"type": "object", "required": ["copied", "extra", "right"], "properties": {
    "copied": {"type": "string"}, "extra": {"type": "string"}, "right": {"type": "boolean"}}}
LINE = {"type": "object", "required": ["say"], "properties": {"say": {"type": "string"}}}
FITS = {"type": "object", "required": ["a_fact", "b_line", "clash", "fits"], "properties": {
    "a_fact": {"type": "string"}, "b_line": {"type": "string"}, "clash": {"type": "string"}, "fits": {"type": "boolean"}}}
NONE = re.compile(r"\W*(none|nothing)?\W*$", re.I)
# Words that change everything if they are wrong.
STRONG = re.compile(r"\d+|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|(?:twen|thir|for|fif|six|seven|"
                    r"eigh|nine)ty|hundreds?|thousands?|millions?|billions?|half|twice|double|all|both|every|always|never|no|"
                    r"not|only|most|none|first|last")
DENIED = re.compile(r"\b(not|no|never|without|nor|neither)\b")
MIXABLE = re.compile(rf"\b({STRONG.pattern}|than|more|less|fewer|before|after)\b", re.I)
# Words that carry no fact of their own.
GLUE = set("""while other others really even still very much when during instead rather thing things way keep keeps
actually yet here now around between because called means work works working happen happens use uses used using makes
making made take takes get gets getting goes going come comes start starts begin begins let lets help helps seem seems
needs become becomes move moves too also""".split())
CONFIRMED = "Every line was found in the sources below."
UNCONFIRMED = "NOT CONFIRMED: read this before you post the video."
NOT_ABOUT = (r"\bhuss\w*|\b(in|like) (this|a|my|that) (town|world|city)\b|\b(every(body|one) (does|follows) \w+( strange)?( rule)?|except (for )?me"
             r"|viral|trend\w*|formats?|style|type|kind|videos?|shorts?|stor(y|ies)|sounds?|funny|made[- ]up|make|with|of)\b|[\"\u201c\u201d]")
MADE_UP = "This is a made-up story, so there are no facts to check."
PLACE = r"\bin (?:this|a|my|that) (town|world|city|village|school|country|family|house|island|planet|street)\b"
CHOICES = {"type": "object", "required": ["pictures"], "properties": {
    "pictures": {"type": "array", "items": {"type": "integer"}}}}
PAGES = {"type": "object", "required": ["about"], "properties": {
    "about": {"type": "array", "maxItems": 4, "items": {"type": "integer"}}}}
FIND = {"type": "object", "required": ["search", "thing"], "properties": {"search": {"type": "string"}, "thing": {"type": "string"}}}
MAIN = {"type": "object", "required": ["looks", "name"], "properties": {"looks": {"type": "string"}, "name": {"type": "string"}}}
SCENE = {"type": "object", "required": ["scene"], "properties": {"scene": {"type": "string"}}}
ACTED = {"type": "object", "required": ["scene", "moves"], "properties": {"scene": {"type": "string"}, "moves": {"type": "string"}}}
RULE = {"type": "object", "required": ["rule", "hero"], "properties": {"rule": {"type": "string"}, "hero": {"type": "string"}}}
STORY = {"type": "object", "required": ["examples", "title", "post", "hashtags"], "properties": {
    "examples": {"type": "array", "minItems": 3, "maxItems": 5, "items": {"type": "string"}},
    **{key: {"type": "string"} for key in ("title", "post")},
    "hashtags": {"type": "array", "maxItems": 5, "items": {"type": "string"}}}}
MORE = {"type": "object", "required": ["examples"], "properties": {"examples": STORY["properties"]["examples"]}}
END = {"type": "object", "required": ["instead", "ending"], "properties": {
    "instead": {"type": "string"}, "ending": {"type": "string"}}}
VERDICT = {"type": "object", "required": ["yes"], "properties": {"yes": {"type": "boolean"}}}

ROLE = "You help to make short videos that are true to their sources. You do each task by filling in a form."
WRITER = """Write the script of a short vertical video that people watch to the end.
- Line 1 is the hook: what the video is about and what is surprising about it, in under 12 words. No \
greeting, no "did you know", no "in this video".
- Then one idea per line, each line a short spoken sentence of 6 to 16 words. Every line gives something new.
- The last line pays off the hook or leaves a thought. Do not ask for likes or follows.
- Plain spoken words. Write numbers the way they are said. No emoji, no stage directions.
- "show" is what a photo should show during that line: 1 to 3 plain words for a thing that can be \
photographed, such as "octopus" or "coral reef". Different for each line where possible.
- "hashtags" are 3 to 5 words without #."""
GROUNDED = """
- For each line, first copy into "fact" the sentence of the notes that it rests on, word for word. Then "say" tells \
that same fact in plain spoken words and adds nothing to it: no reason, purpose, number or comparison of your own. \
Each line uses another fact.
- "post" is one or two sentences to post with the video, which say only what the lines say."""

TOWN = """Think up a place with one strange rule that everybody there follows, for a very short, absurd and funny video.
- "rule": what everybody there does, starting with a verb in the third person. One action that is silly, simple and \
easy to see in a picture, and has to do with what it should be about. 3 to 8 words.
- "hero": the one person who does not follow it, in 10 to 15 words, starting with "A": age, hair, clothes, colors. Only \
what they look like, not what they do. A character of your own, never a known one."""
TELL = """Write the middle of the story, in plain spoken words and in the present tense.
- "examples": 4 sentences of 8 to 14 words. In every one somebody else in that place follows exactly this rule, in \
a situation where it is a bad idea. All different, each more ridiculous than the one before.
- "title": the rule in a few words. "post": one sentence to post with it. "hashtags": 3 to 5 words without #."""
LAST = """Write the last two lines. The hero says them about themselves, with a completely straight face. The hero is the \
only one there who never does what the rule says, and must not do it in these lines either.
- "instead": starts with "I". What the hero does at that moment instead: something calm and very normal. 4 to 10 words.
- "ending": starts with "And". A big, silly surprise that happens to the hero because of it, which nobody saw coming. Not \
the same words again. 5 to 14 words."""
PACE = 2.8  # Words said in a second.
BLOCKS = ("3D render of a toy world made of plastic blocks, blocky characters with square heads and simple faces, bright daylight, "
          "cinematic, no logos")

ARTIST = """You think up the pictures for a short video. An artist who has not read the script paints them from your \
words alone. So write in plain English, whatever the language of the script, and name only things that can be seen: \
who or what, what it does, where, and the light. Never ask for words, letters, numbers, signs, charts or screens."""
CARTOON = "bold colorful cartoon, thick clean outlines, bright flat colors, simple background"
MOVES = ("\n- \"moves\": one or two sentences, at most 30 words: what those people, animals and things do during the next three "
         "seconds. Big, clear, funny movements of the whole body, such as jumping, running, falling, waving or shouting.")
FRAMED = "One tall scene, with the main thing large and a little above the middle, and without any text."
PAINTED = "Made with AI (FLUX.2 klein) for this video. They are not photos."
ACTING = "Made with AI (FLUX.2 klein and FastWan 2.2) for this video. Nothing in it was filmed."


class ShortError(Exception):
    pass


def slug(text):
    return re.sub(r"[^\w \-]", "", text).strip()[:60].strip() or "Short"


def split_script(text):
    """The user's own words, cut into lines at the ends of sentences and never changed."""
    pieces = re.split(r"(?<=[.!?\u2026])\s+|\n+", text.strip())
    return [p.strip() for p in pieces if re.search(r"\w", p)]


def word_times(line, start, lasts, pauses=()):
    """[(word, from, to)]. Longer words get more of the time, and a comma in the text
    is matched to the pause in the recording that is nearest to where it should be."""
    words = line.split()
    weights = [len(re.sub(r"\W", "", w)) + 2 for w in words]
    stops = [n for n, w in enumerate(words[:-1]) if re.search(r"[.,;:!?\u2026]$", w)]
    edges, left, first = [], [tuple(p) for p in pauses], 0  # (first word, last word, from, to)
    begin = 0.0
    for stop in stops:
        guess = begin + (lasts - begin) * sum(weights[first:stop + 1]) / sum(weights[first:])
        near = min((p for p in left if p[0] > begin), key=lambda p: abs(p[0] - guess), default=None)
        if near and abs(near[0] - guess) < 0.7:
            edges.append((first, stop, begin, near[0]))
            begin, first = near[1], stop + 1
            left = [p for p in left if p[0] > near[0]]
    edges.append((first, len(words) - 1, begin, lasts))
    times = []
    for first, last, begin, end in edges:
        weights[last] += 4  # The last word before a pause is drawn out.
        scale = (end - begin) / sum(weights[first:last + 1])
        for n in range(first, last + 1):
            times.append((words[n], start + begin, start + begin + weights[n] * scale))
            begin += weights[n] * scale
    return times


def groups(times, most=3, letters=16):
    """Put words together in the few that are on screen at once."""
    out = []
    for item in times:
        last = out[-1] if out else None
        if (last and len(last) < most and sum(len(w) + 1 for w, _, _ in last) + len(item[0]) <= letters
                and not re.search(r"[.,;:!?\u2026]$", last[-1][0])):
            last.append(item)
        else:
            out.append([item])
    return out


def captions(lines, spoken):
    """Subtitles in which the word being said lights up, in the ASS format."""
    def clock(seconds):
        hundredths = round(seconds * 100)
        return f"{hundredths // 360000}:{hundredths // 6000 % 60:02}:{hundredths // 100 % 60:02}.{hundredths % 100:02}"
    out = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {WIDE}", f"PlayResY: {HIGH}", "WrapStyle: 0",
           "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
           "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
           "MarginR, MarginV, Encoding",
           # High enough to stay clear of the buttons and text that the apps put at the bottom.
           "Style: Words,Arial Black,104,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,9,3,2,"
           "90,90,620,1", "", "[Events]",
           "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    start = 0
    for line, voice in zip(lines, spoken):
        for group in groups(word_times(line, start, voice["lasts"], voice["pauses"])):
            for number, (_, begin, _) in enumerate(group):
                end = group[number + 1][1] if number + 1 < len(group) else group[-1][2]
                words = [re.sub(r"[{}\\]", "", w).upper() for w, _, _ in group]
                words[number] = "{\\c&H00E1FF&}" + words[number] + "{\\c&HFFFFFF&}"
                out.append(f"Dialogue: 0,{clock(begin)},{clock(end)},Words,,0,0,0,,{' '.join(words)}")
        start += voice["lasts"] + GAP
    return "\n".join(out) + "\n"


def plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def find_pictures(words, limit=4):
    """Freely licensed photos from Wikimedia Commons: [{address, credit}]."""
    query = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 20,
             "gsrsearch": f"{words} filetype:bitmap", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
             "iiurlwidth": 1280, "iiextmetadatafilter": "LicenseShortName|Artist"}
    found = []
    reply = json.loads(web.patient_fetch(COMMONS + urlencode(query))[2])
    for page in sorted(reply.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99)):
        info = (page.get("imageinfo") or [{}])[0]
        facts = {k: plain(v.get("value")) for k, v in (info.get("extmetadata") or {}).items()}
        license, name = facts.get("LicenseShortName", ""), page["title"].removeprefix("File:")
        if (info.get("mime") in ("image/jpeg", "image/png") and min(info.get("width", 0), info.get("height", 0)) >= 700
                and FREE.match(license)):
            found.append({"address": info.get("thumburl") or info["url"],
                          "credit": f"{name}, by {facts.get('Artist') or 'unknown'}, {license}, "
                                    f"{info.get('descriptionurl', 'Wikimedia Commons')}"})
    return found[:limit]


def stem(word):
    return re.sub(r"(ing|ed|es|s|ly)$", "", word)[:6]


def bare(text):
    return " ".join(re.findall(r"\w+", re.sub(r"n['\u2019]t\b", " not", text.lower())))


def quote(copied, notes):
    """What the model says it copied, as it really stands in the notes. "" if a sentence of it is not there."""
    known, real = [(s, f" {bare(s)} ") for s in split_script(notes)], []
    for sentence in split_script(copied):
        row = bare(sentence).split()
        runs = [f" {' '.join(row[n:n + 3])} " for n in range(max(1, len(row) - 2))]
        most, found = max(((sum(run in text for run in runs), s) for s, text in known), default=(0, ""), key=lambda k: k[0])
        if most < 0.6 * len(runs):
            return ""
        real.append(found)
    return " ".join(dict.fromkeys(real))


def new_words(say, notes, proof):
    """The words of a line that its source does not use in any form. Numbers and words such as
    "all" and "never" have to be in the very sentence that the line rests on."""
    known, exact = notes.lower(), bare(proof).split()
    strong = [w for w in dict.fromkeys(bare(say).split()) if STRONG.fullmatch(w)]
    return [w for w in strong if w not in exact] + [
        w for w in words(say) if w not in strong and w not in GLUE and stem(w) not in known]


def repeats(say, other):
    """Whether a line says little that another line does not."""
    known, new = {stem(w) for w in words(other)}, {stem(w) for w in words(say)}
    return len(new & known) >= 0.8 * len(new)


class Line:
    """Makes one video. `box` is the Toolbox; `ask` and `judge` put a question to the
    model, with a picture for `judge`, and return an answer in the given shape."""

    def __init__(self, box, ask, judge, temp):
        self.box, self.ask, self.judge, self.temp = box, ask, judge, Path(temp)
        self.notes = []  # What the user should know about this video.
        self.sources, self.checked, self.doubts, self.sure = [], [], [], False
        self.music, self.topic, self.story, self.hero = "auto", "", False, ""
        self.lasts, self.useful = {}, {}  # Seconds of each line, and of each moving picture.

    def _go_on(self):
        if self.box.stopping.is_set():
            raise ShortError("Stopped by the user.")

    def _addon(self, name):
        return addons.get(self.box.home, name, self.box.stopping, self.box.online, self.box.tell)

    # Stations, in order.

    def research(self, topic):
        """The words of the sources themselves, not a summary, so that lines can be checked against them."""
        why = "Spedicus was started offline."
        for name, text in self.box.library.search(topic, 2):
            self.sources.append((f"Your library, {name}", text[:1200]))
        if self.box.online:
            self.box.tell("1. Looking up the facts.")
            find = self.ask(ROLE, f"A video will be about: {topic}\n\nFill in: \"search\", what to type into an encyclopedia to "
                                  "find that out, 1 to 4 words; \"thing\", the noun that would be the title of the page about it: "
                                  "the animal, person, place, object or event, never what it is like.", FIND)
            asked = {stem(w) for w in words(topic)}  # The model may guess a wrong name, so only the topic's own words count.
            names = [n for part in ("thing", "search") if (n := [stem(w) for w in words(find[part]) if stem(w) in asked])][:1]
            names = names[0] if names else []
            why, pages = "No page about it was found.", {}
            for query in dict.fromkeys((find["thing"], find["search"])):
                self._go_on()
                try:
                    pages.update({page[1]: page for page in web.search(query)[1] if page[1] not in pages})
                except web.WebError as exc:
                    why = str(exc).split(" Do not search")[0]
            pages = self.fitting(topic, list(pages.values())) if pages else []
            # The page that has just the name of the thing comes first.
            named = find["thing"].lower().rstrip("s")
            for _, address, _ in sorted(pages, key=lambda page: page[0].lower().rstrip("s") != named):
                self._go_on()
                try:
                    address, title, text = web.patiently(lambda: web.read(address))
                except web.WebError as exc:
                    why = str(exc)
                    continue
                # A page that hardly names the thing is about something else, whatever the model thinks.
                if not names or any(n in title.lower() or text.lower().count(n) >= 5 for n in names):
                    told = "\n".join(line for line in text.splitlines() if len(line) > 60)  # Sentences, not tables and menus.
                    self.sources.append((f"{title}, {address}", relevant(told or text, topic, 3000)))
                if len(self.sources) >= 3:
                    break
        if not self.sources:
            self.notes.append(f"No sources could be reached, so the facts come from the model's memory. Check them. {why}")
            self.box.tell("No sources could be reached.")
        return "\n\n".join(f"From {name}:\n{text}" for name, text in self.sources)[:9000]

    def fitting(self, topic, pages):
        """The pages that are about the topic, and not about a film or a ship with the same name."""
        listed = "\n".join(f"{n}. {title}: {summary[:200]}" for n, (title, _, summary) in enumerate(pages, 1))
        picked = self.ask(ROLE, f"A video will be about: {topic}\n\nWhich of these pages can explain that? Give the numbers of the "
                                "best four at most. A page about the thing in general is better than one about a single kind. Leave out "
                                f"films, music, places and products that only have a similar name.\n\n{listed}", PAGES)["about"]
        return [pages[n - 1] for n in dict.fromkeys(picked) if isinstance(n, int) and 0 < n <= len(pages)]

    def write(self, topic, seconds, facts, avoid=()):
        self.box.tell("2. Writing the script.")
        words = int(seconds * 2.5)
        request = (f"{WRITER}{GROUNDED}\n\nTopic: {topic}\nLength: about {seconds} seconds, so about {words} spoken words "
                   f"in {max(4, round(words / 11))} lines.\n"
                   + ("Use only facts from the notes." if facts else "There are no notes. Use only facts you are sure of."))
        if avoid:
            request += "\nThe notes do not say this, so leave it out:\n" + "\n".join(f"- {a}" for a in avoid)
        script = self.ask(ROLE, request, SCRIPT, notes=facts, steady=False)
        script["caption"] = script.pop("post")
        lines, script["lines"] = script["lines"], []
        for line in lines:  # Nothing empty, and nothing twice.
            if re.search(r"\w", line["say"]) and not any(repeats(line["say"], l["say"]) for l in script["lines"]):
                script["lines"].append(line)
        known = bare(facts)
        for number, line in enumerate(script["lines"], 1):  # Small models like to copy whole sentences. Nobody talks like that.
            if len(line["say"].split()) > 17 or bare(line["say"]) in known:
                self._go_on()
                self.box.tell(f"2. Putting line {number} of {len(script['lines'])} in plain words.")
                line["say"] = self.retell(line["say"]) or line["say"]
        if len(script["lines"]) < 3:
            raise ShortError("The model did not write a usable script. Try again, or give the exact words to say.")
        return script

    def retell(self, fact):
        return " ".join(self.ask(ROLE, "Tell a friend the most interesting part of this in one short sentence of at most 14 words. "
                                       "Use everyday words of your own instead of copying, and add nothing that it does not say."
                                       f"\n\n{fact}", LINE)["say"].split())

    def trim(self, say, fact, added):
        """The line without what its source does not say. Often it is only one word, such as "tiny"."""
        return " ".join(self.ask(ROLE, f"The source says: {fact}\n\nLine: {say}\n\nThe source does not say: {', '.join(added)}. "
                                       "Write the line again without that and without another word for it. Keep the rest, in at "
                                       "most 14 words.", LINE)["say"].split())

    def confirm(self, say, facts):
        """Check one line against the sources: {"ok", "copied", "where"}."""
        rule = ("Compare it with the notes, part by part: who, what, how many, when, where, and above all why. Other words "
                "for the same thing are fine.\n"
                "- \"copied\": the sentences of the notes that the line rests on, word for word, or \"none\".\n"
                "- \"extra\": what the line claims beyond those sentences, or \"nothing\". A reason or purpose (\"to\", "
                "\"because\", \"so that\") is extra unless the notes give that same reason. A line may leave things out: "
                "that is never extra.\n"
                "- \"right\": true if nothing is extra and nothing contradicts the notes." if facts else
                "Someone who tends to make things up wrote it.\n"
                "- \"copied\": what is known about it.\n"
                "- \"extra\": the parts that are not well known to be true, or \"nothing\".\n"
                "- \"right\": true only if every part, above all any reason given, is well known to be true.")
        added = []
        found = self.ask(ROLE, f"Check this line of a video. {rule}\nA line that states no fact at all, such as an opinion, "
                               f"is right.\n\nLine: {say}", CLAIM, notes=facts)
        ok, copied = found["right"], plain(found["copied"])
        if NONE.match(copied):
            copied = ""
        if facts:
            # Small models overlook what was added. So the model has to show where the notes say it, and code looks.
            claimed, copied = copied, quote(copied, facts)
            if claimed and not copied:
                ok = False
            elif ok and not copied:
                # A line with a number or a word like "never" is not an opinion.
                ok = not any(map(STRONG.fullmatch, bare(say).split())) and not self.ask(
                    ROLE, "Does this line state something that can be looked up, rather than an opinion, a question or a "
                          f"feeling?\n\nLine: {say}", VERDICT)["yes"]
            elif ok:
                added = self._added(say, copied, facts)
                ok = not added
                if ok and (MIXABLE.search(bare(say)) or DENIED.search(bare(copied)) or bare(claimed) not in bare(copied)):
                    ok = self._fits(say, copied)
        proof = words(copied)
        most, where = max(((sum(w in text.lower() for w in proof), name) for name, text in self.sources), default=(0, ""))
        return {"ok": ok, "copied": copied, "where": where if most else "", "added": added}

    def _added(self, say, fact, facts):
        """The words of a line that the notes do not say in any way."""
        extra, known = new_words(say, facts, fact), facts.lower()
        if not extra:
            return []
        same = self.ask(ROLE, "Some words of a line are not in the notes. For each one, copy the words of the notes that mean "
                              "the same thing in the same place, or write \"none\" if the notes do not say it in any way."
                              f"\n\nLine: {say}\n\nWords: {', '.join(extra)}",
                        {"type": "object", "required": extra, "properties": {w: {"type": "string"} for w in extra}},
                        notes=facts)
        return [e for e in extra if NONE.match(same[e]) or not any(stem(w) in known for w in words(same[e]))]

    def _fits(self, say, fact):
        """The right words may still be the wrong way round, such as two hearts for the body and one for the gills."""
        return self.ask(ROLE, f"Fact: {fact}\nLine: {say}\n\nDoes the line get something the wrong way round?\n"
                              "- \"a_fact\": how many of what do what, in the fact, such as \"3 dogs: guard the gate; 1 dog: "
                              "sleeps\".\n- \"b_line\": the same for the line.\n- \"clash\": what the line swaps, or which "
                              "number, order or direction differs from the fact. \"nothing\" if the line only leaves out "
                              "details or uses other words.\n- \"fits\": true if nothing clashes.", FITS)["fits"]

    def check(self, script, facts, final=False):
        """Check each line by itself. A wrong one is written again once, and dropped if it
        is still wrong. With `final` the user wrote the words, so they are only reported."""
        self.checked, doubtful = [], []
        # The title and the text to post are checked like lines of the script.
        title, caption = {"say": script["title"]}, {"say": script["caption"]}
        lines = script["lines"] + [title, caption]
        for number, line in enumerate(lines, 1):
            self._go_on()
            self.box.tell(f"3. Checking the facts: line {number} of {len(lines)}.")
            result = self.confirm(line["say"], facts)
            if line is title and not result["ok"] and (short := re.split(r"[:\u2013\u2014]| - ", line["say"])[0].strip()) != line["say"]:
                again = self.confirm(short, facts)
                if again["ok"]:
                    line["say"], result = short, again
            if not result["ok"] and result["copied"] and line is not title and (not final or line is caption):
                better = (self.trim(line["say"], result["copied"], result["added"]) if result["added"]
                          else self.retell(result["copied"]))
                others = [l["say"] for l in script["lines"] if l is not line and l.get("ok", True)]
                if len(better.split()) <= 25 and (line is caption or not any(repeats(better, other) for other in others)):
                    again = self.confirm(better, facts)
                    if again["ok"]:
                        line["say"], result = better, again
            line["ok"] = result["ok"]
            if not result["ok"]:
                doubtful.append(line)
            self.checked.append((line["say"], result))
        # A title that does not hold up gives way to the first line that does, and a caption to the first two.
        script["title"] = title["say"] if title["ok"] else next(
            (l["say"].rstrip(".") for l in script["lines"] if l["ok"]), title["say"])[:100]
        script["caption"] = caption["say"] if caption["ok"] else (
            " ".join([l["say"] for l in script["lines"] if l["ok"]][:2]) or script["title"])
        doubtful = [l for l in doubtful if l is not title and l is not caption]
        self.doubts = [l["say"] for l in doubtful]
        kept = [l for l in script["lines"] if l["ok"]]
        if doubtful and not final and len(kept) >= 3:
            self.notes.append("Left out because the sources do not say so: " + " ".join(l["say"] for l in doubtful))
            script["lines"], doubtful = kept, []
        if doubtful:
            self.notes.append("Could not be confirmed, so check before posting: " + " ".join(l["say"] for l in doubtful))
        self.sure = bool(facts) and not doubtful
        said = {l["say"] for l in script["lines"]} | {script["title"], script["caption"]}
        self.checked = [(say, result) for say, result in self.checked if say in said]
        return script

    def report(self):
        """What facts.txt says: each line and what it rests on."""
        if self.story:
            return MADE_UP + "\n"
        out = [CONFIRMED if self.sure else UNCONFIRMED, ""]
        for say, result in self.checked:
            out += [f"{'OK' if result['ok'] else 'NOT CONFIRMED'}: {say}",
                    f"    {result['where'] or 'No source'}: {result['copied'][:400] or 'nothing'}", ""]
        names = list(dict.fromkeys(name for name, _ in self.sources))
        return "\n".join(out + ["Sources:"] + (names or ["None could be reached."])) + "\n"

    def plan(self, text):
        """The user wrote the words, so only pictures and a caption are needed."""
        self.box.tell("2. Planning pictures for your script.")
        lines = split_script(text)
        listed = "\n".join(f"{n}. {l}" for n, l in enumerate(lines, 1))
        made = self.ask(ROLE, f"{WRITER}\n- \"caption\" is one or two sentences to post with it.\n\nThis script is final:\n"
                              f"{listed}\n\nGive a title, a caption, hashtags and, for each of the {len(lines)} lines, what "
                              "to show.", SHOTS)
        show = (made["show"] + [made["title"]] * len(lines))[:len(lines)]
        return {**made, "lines": [{"say": l, "show": s} for l, s in zip(lines, show)]}

    def tell_story(self, topic, seconds):
        """A made-up story of the kind "In this town, everybody ... Except me." The model thinks it up, code keeps the form."""
        self.box.tell("1. Thinking up the story.")
        place = (re.search(PLACE, topic, re.I) or ["", "town"])[1].lower()
        writer = "You write funny short stories by filling in a form."
        # Only what it should be about. What the user said of the kind of video would end up in the story.
        about = " ".join(re.sub(NOT_ABOUT, " ", topic, flags=re.I).split()).strip(" ,.:;-\"'")
        wish = f"The place: this {place}\nWhat it should be about: {about if words(about) else 'anything, so surprise the user'}"
        start = self.ask(writer, f"{TOWN}\n\n{wish}", RULE, steady=False)
        rule = re.sub(rf"^(in this {place},? )?((everybody|everyone|they|all|who) )+", "", start["rule"].strip(" ."), flags=re.I)
        rule = re.sub(rf",? (in this {place}|except .*)$", "", rule[:1].lower() + rule[1:], flags=re.I)
        task = f"{TELL}\n\n{wish}\nThe rule: In this {place}, everybody {rule}.\nThe hero: {start['hero']}"
        made = self.ask(writer, task, STORY, steady=False)
        # The first line and the last three take about 32 words. The examples fill the rest of the time.
        examples, fresh, wanted = [], made["examples"], seconds * PACE - 32
        for _ in range(6):
            for line in [line for text in fresh for line in split_script(text)]:  # One sentence for each picture.
                if sum(len(e.split()) for e in examples) < wanted and re.search(r"\w", line) and not any(
                        repeats(line, other) for other in examples):
                    examples.append(line.strip())
            if sum(len(e.split()) for e in examples) >= wanted:
                break
            self._go_on()
            fresh = self.ask(writer, f"{task}\n\nThese are already in the story:\n" + "\n".join(examples) + "\n\nGive 4 more "
                             "\"examples\" with other people, animals or things in other places, each crazier than these.",
                             MORE, steady=False)["examples"]
        story = "\n".join([f"The rule: In this {place}, everybody {rule}.", *examples, "Except me."])
        for _ in range(3):  # Small models like to make the hero do the same as everybody else.
            last = self.ask(writer, f"{LAST}\n\nThe hero: {start['hero']}\nThe story so far:\n{story}", END, steady=False)
            if not repeats(last["ending"], last["instead"]) and not self.ask(
                    "You read a story closely and answer yes or no.", f"Somebody says: \"{last['instead']} {last['ending']}\"\nIs that "
                    f"person doing this: {rule}?", VERDICT)["yes"]:
                break
            self._go_on()
        lines = [f"In this {place}, everybody {rule}.", *examples,
                 "Except me." + " Huss, huss, huss." * bool(re.search(r"\bhuss\b", topic, re.I)), last["instead"], last["ending"]]
        lines = [line.strip() for line in lines if re.search(r"\w", line)]
        self.hero = start["hero"].strip(" .")
        return {"title": made["title"], "caption": made["post"], "hashtags": made["hashtags"],
                "lines": [{"say": line, "show": " ".join(words(rule)[:3])} for line in lines]}

    def speak(self, lines, voice):
        self.box.tell("4. Recording the voiceover.")
        job = self.temp / "voice.json"
        job.write_text(json.dumps({"voice": voice, "speed": 1.08, "lines": lines}), encoding="utf-8")
        spoken = json.loads(addons.work(self._addon("voice"), "voice", job, self.temp, stopping=self.box.stopping))
        length = sum(v["lasts"] + GAP for v in spoken)
        if length > MOST:
            raise ShortError(f"The script takes {length:.0f} seconds to say, and the most is {MOST}. Make it shorter.")
        return spoken

    def own_pictures(self, place):
        found = self.box._path(place)
        files = sorted(found.iterdir()) if found.is_dir() else [found]
        files = [f for f in files if f.suffix.lower() in STILLS + FILMS and f.is_file()]
        if not files:
            raise ShortError(f"There are no pictures or video clips in {found}")
        return files

    def match(self, lines, files):
        """Choose one of the user's own files for each line. Clips are used in order."""
        in_order = [files[n % len(files)] for n in range(len(lines))]
        stills = [f for f in files if f.suffix.lower() in STILLS][:12]
        if len(files) < 2 or len(stills) < len(files):
            return in_order
        seen = []
        for number, file in enumerate(stills, 1):
            self._go_on()
            self.box.tell(f"5. Looking at your pictures: {number} of {len(stills)}.")
            try:
                seen.append(self.box.looker(file.read_bytes(), "What does this picture show? Answer in at most 12 words."))
            except RuntimeError:  # The model cannot see.
                self._go_on()
                return in_order
        listed = "\n".join(f"Picture {n}: {' '.join(s.split())[:150]}" for n, s in enumerate(seen, 1))
        said = "\n".join(f"Line {n}: {l['say']}" for n, l in enumerate(lines, 1))
        chosen = self.ask("You choose pictures for a video.", f"{listed}\n\n{said}\n\nFor each of the {len(lines)} lines in "
                          "order, give the number of the picture that fits best. Use each picture once before using "
                          "any again.", CHOICES)["pictures"]
        return [stills[chosen[n] - 1] if n < len(chosen) and 1 <= chosen[n] <= len(stills) else in_order[n]
                for n in range(len(lines))]

    def drawn(self, lines):
        """An animated scene for each line: [(scene, credit)]."""
        self.box.tell("5. Planning the animation.")
        scenes = art.plan(self.ask, lines, self.box.home / "art", self.box.online, self.topic)
        if not any(s["art"] for s in scenes):
            self.notes.append("The artwork could not be reached, so it has moving backgrounds without pictures.")
        return [(s, art.CREDIT if s["art"] else "") for s in scenes]

    def describe(self, lines, style, moving=False):
        """What to paint for each line, and what moves in it: [(description, moves)]. Small models describe a thing differently each time, so the main one is
        described once, and code puts those words in every picture that shows it."""
        listed = "\n".join(l["say"] for l in lines)
        script = f"The video is about: {self.topic}\nIts script:\n{listed}\n\n"

        def form(request, shape, instead):
            self._go_on()
            try:
                return self.ask(ARTIST, script + request, shape, steady=False)
            except RuntimeError:
                self._go_on()
                return instead
        self.box.tell("5. Planning the pictures.")
        if self.hero:
            script += "The narrator, who says \"I\", is the main character. Everybody else is a different person.\n\n"
        main = {"looks": self.hero, "name": "narrator"} if self.hero else form(
            "Which one person, animal or thing is seen most in this video?\n- \"looks\": what it looks like, in 10 to 20 "
            "words: its kind, colors, shape and what makes it easy to recognize. Not what it does.\n- \"name\": what to "
            "call it, in one or two words.", MAIN, {"looks": "", "name": ""})
        name, looks, described = (words(main["name"]) or [""])[-1], main["looks"].strip(" .\n"), []
        shown = re.compile(rf"\b{re.escape(name.removesuffix('s'))}(s?es|s)?\b", re.I)
        for number, line in enumerate(lines, 1):
            self.box.tell(f"5. Planning picture {number} of {len(lines)}.")
            scene = form(f"Describe the picture for line {number}: {line['say']}\n- \"scene\": one or two sentences, at most 40 "
                         "words, that show what this line says. Not the same view as for the other lines."
                         + (f" If the {name} is in it, call it \"{name}\"." if name else "")
                         + MOVES * moving, ACTED if moving else SCENE, {"scene": ""})
            moves, scene = " ".join(scene.get("moves", "").split()[:45]), " ".join(scene["scene"].split()[:60]) or line["show"]
            seen = f" Main subject: {looks}." if name and looks and shown.search(scene) else ""
            if self.hero:
                scene = re.sub(r"\bnarrator\b", "main character", scene, flags=re.I)
            # What stands in quotes would be written in the picture.
            described.append([re.sub('["\u201c\u201d]', "", text) for text in (
                f"{scene.rstrip('.')}.{seen} Style: {style}. {FRAMED}",
                f"{moves or 'Everybody moves and talks.'} {scene.rstrip('.')}. Lively movement, steady camera. Style: {style}.")])
        return described

    def painted(self, lines, style, moving=False):
        """A new picture for each line, `moving` or not: [(file or None, credit)]. All are described first, since painting
        takes the chat model off the graphics card. They show no facts, so nothing is checked against them."""
        chosen, down, why, slow, box = [], 0, "", False, copy.copy(self.box)
        described = self.describe(lines, style, moving)
        for number, (description, _) in enumerate(described):
            self._go_on()
            pick, step = (None, ""), f"5. Picture {number + 1} of {len(lines)}."
            box.tell = lambda text, step=step: self.box.tell(f"{step} {text}")
            if down < 2:  # After two failures in a row the others would fail too.
                try:
                    made, work, card = paint.paint(box, description, "tall")
                    try:
                        pick = Path(shutil.move(made, self.temp / f"painted{number}.png")), PAINTED
                    finally:
                        shutil.rmtree(work, ignore_errors=True)
                    down, slow = 0, slow or not card
                except (addons.AddonError, paint.PaintError, OSError) as exc:
                    self._go_on()
                    down, why = down + 1, str(exc)
            chosen.append(pick)
        if slow:
            self.notes.append("No graphics card could be used, so painting took very long and the pictures are less sharp.")
        if moving:
            chosen = self.acted(chosen, [moves for _, moves in described], box)
        if missing := sum(not file for file, _ in chosen):
            self.notes.append(f"{missing} of the {len(chosen)} pictures could not be painted, so those lines are animated. {why}")
        return chosen

    def acted(self, chosen, moves, box):
        """Let the painted pictures move. One that cannot stays as it is."""
        wanted, done, down, why = [n for n, (file, _) in enumerate(chosen) if file], [], 0, ""
        for number in wanted:
            self._go_on()
            box.tell = lambda text, number=number: self.box.tell(f"5. Moving scene {number + 1} of {len(chosen)}. {text}")
            if down == 2:
                break
            try:
                made, work, self.useful[number], _ = paint.move(box, chosen[number][0], moves[number], self.lasts.get(number, 4))
                try:
                    chosen[number] = Path(shutil.move(made, self.temp / f"moving{number}.avi")), ACTING
                finally:
                    shutil.rmtree(work, ignore_errors=True)
                done.append(number)
                down = 0
            except (addons.AddonError, paint.PaintError, OSError) as exc:
                self._go_on()
                down, why = down + 1, str(exc)
        if len(done) < len(wanted):
            self.notes.append(f"{len(wanted) - len(done)} of the {len(chosen)} scenes could not be made to move, so they are "
                              f"pictures. {why}")
        return chosen

    def pictures(self, lines, place, look="animated"):
        """[(file or scene to draw or None, credit)] for each line."""
        if place:
            return [(file, "") for file in self.match(lines, self.own_pictures(place))]
        look, _, style = (part.strip() for part in look.partition(":"))
        if look.lower() in ("painted", "video"):
            return self.filled(lines, self.painted(lines, style or CARTOON, look.lower() == "video"))
        if look != "photos" or not self.box.online:
            return self.drawn(lines)
        self.box.tell("5. Finding pictures that may be used freely.")
        chosen, used, known, down = [], set(), {}, 0
        for number, line in enumerate(lines):
            self._go_on()
            words, pick = " ".join(line["show"].split()[:5]), (None, "")
            try:
                if words not in known and down < 2:
                    known[words] = find_pictures(words)
                for photo in known.get(words, []):
                    if photo["address"] in used:
                        continue
                    used.add(photo["address"])
                    data = web.download(photo["address"])
                    if not self.judge(data, f"Does this picture clearly show {words}? Say no to maps, charts, "
                                            "drawings of text, logos and anything unpleasant.", VERDICT)["yes"]:
                        continue
                    file = self.temp / (f"photo{number}." + ("png" if data.startswith(b"\x89PNG") else "jpg"))
                    file.write_bytes(data)
                    pick = file, photo["credit"]
                    break
            except (web.WebError, ValueError, KeyError):
                down += 1
            chosen.append(pick)
        if not any(file for file, _ in chosen):
            self.notes.append("No free photos could be found or reached, so it is animated.")
        return self.filled(lines, chosen)

    def filled(self, lines, chosen):
        """A line without a picture of its own gets an animated scene."""
        gaps = [n for n, pick in enumerate(chosen) if not pick[0]]
        if gaps:
            for n, scene in zip(gaps, self.drawn([lines[n] for n in gaps])):
                chosen[n] = scene
        return chosen

    def draw(self, scenes):
        """Have the animated scenes drawn, a few at a time: {number: (scene, frames)} -> their files."""
        if not scenes:
            return
        folder, program = self._addon("scenes"), self._program()
        self.box.tell(f"6. Drawing {len(scenes)} animated scenes.")

        def one(item):
            number, (scene, frames) = item
            job, out = self.temp / f"scene{number}.json", self.temp / f"drawn{number}"
            out.mkdir()
            job.write_text(json.dumps({"wide": WIDE, "high": HIGH, "rate": RATE, "scenes": [
                {**scene, "frames": frames, "file": str(self.temp / f"scene{number}.mp4")}]}), encoding="utf-8")
            addons.work(folder, "scene", job, program, out, stopping=self.box.stopping)
        with ThreadPoolExecutor(max(1, min(3, (os.cpu_count() or 2) // 2))) as pool:
            list(pool.map(one, scenes.items()))

    def _program(self):
        return next((self._addon("video") / "imageio_ffmpeg" / "binaries").glob("ffmpeg*"))

    def _ffmpeg(self, *args):
        self._go_on()
        # In the temporary folder with short names, since filters stumble over colons and quotes in paths.
        command = [self._program(), "-hide_banner", "-nostdin", "-y", *args]
        return addons.run(command, self.box.stopping, 1200, self.temp, True)

    def scene(self, number, file, frames):
        """One line's stretch of video: a moving picture, a clip or a colored background."""
        name = f"scene{number}.mp4"
        end = ["-frames:v", frames, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", 14,
               "-pix_fmt", "yuv420p", "-video_track_timescale", 15360, name]
        fill = f"scale={WIDE}:{HIGH}:force_original_aspect_ratio=increase,crop={WIDE}:{HIGH}"
        if file is None:
            dark, light = COLORS[number % len(COLORS)]
            source = f"gradients=s={WIDE}x{HIGH}:r={RATE}:c0={dark}:c1={light}:n=2:speed=0.012:seed={number + 1}"
            self._ffmpeg("-f", "lavfi", "-i", source, "-vf", "setsar=1", *end)
            return name
        # Wide pictures keep most of their width, in front of a blurred copy of themselves.
        front = f"scale={WIDE}:1300:force_original_aspect_ratio=increase,crop={WIDE}:1300"
        layers = (f"[0:v]split[a][b];[a]{fill},gblur=sigma=38,eq=brightness=-0.16[back];[b]{front}[front];"
                  f"[back][front]overlay=0:(H-h)/2-60,setsar=1")
        if file == self.temp / f"painted{number}.png":  # Made in the shape of the screen, so it fills it.
            layers = f"[0:v]{fill},setsar=1"
        if file == self.temp / f"moving{number}.avi":  # Slowed down to last as long as the line, with new steps in between.
            slower = max(1, frames / RATE / self.useful[number])
            self._ffmpeg("-i", file, "-vf", f"trim=start_frame={paint.SETTLES},setpts=(PTS-STARTPTS)*{slower:.4f},"
                         f"minterpolate=fps={RATE}:mi_mode=mci:mc_mode=aobmc:vsbmc=1,{fill.replace(',crop', ':flags=lanczos,crop')},"
                         "unsharp=5:5:0.5,setsar=1,tpad=stop_mode=clone:stop_duration=2", *end)
            return name
        if file.suffix.lower() in FILMS:
            self._ffmpeg("-stream_loop", -1, "-i", file, "-filter_complex", f"{layers},fps={RATE}[v]", "-map", "[v]", *end)
            return name
        still = f"still{number}.png"
        self._ffmpeg("-i", file, "-filter_complex", f"{layers}[v]", "-map", "[v]", "-frames:v", 1, "-update", 1, still)
        # Twice the size first, or the slow zoom would shake.
        grow = f"1+0.10*on/{frames}" if number % 2 == 0 else f"1.10-0.10*on/{frames}"
        self._ffmpeg("-i", still, "-vf", f"scale={WIDE * 2}:-1,zoompan=z='{grow}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':"
                     f"d={frames}:s={WIDE}x{HIGH}:fps={RATE},setsar=1", *end)
        return name

    def edit(self, lines, spoken, pictures):
        scenes, frames = [], [max(2, round((v["lasts"] + GAP) * RATE)) for v in spoken]
        for line, voice, (scene, _) in zip(lines, spoken, pictures):
            if isinstance(scene, dict):
                art.in_step(scene, word_times(line, 0, voice["lasts"], voice["pauses"]))
        try:
            self.draw({n: (file, frames[n]) for n, (file, _) in enumerate(pictures) if isinstance(file, dict)})
        except addons.AddonError as exc:
            self._go_on()
            self.notes.append(f"The animation could not be drawn, so it has colored backgrounds. {exc}")
            pictures = [(None if isinstance(file, dict) else file, credit) for file, credit in pictures]
        for number, (file, _) in enumerate(pictures):
            if not isinstance(file, dict):
                self.box.tell(f"6. Editing scene {number + 1} of {len(lines)}.")
                self.scene(number, file, frames[number])
            scenes.append(f"scene{number}.mp4")
        (self.temp / "scenes.txt").write_text("".join(f"file '{s}'\n" for s in scenes), encoding="utf-8")
        (self.temp / "words.ass").write_text(captions(lines, spoken), encoding="utf-8")
        if self.mix(spoken, [file for file, _ in pictures], frames):
            sounds, joined = ["-i", "mix.wav"], "[1:a]"
        else:
            sounds = [part for n in range(len(lines)) for part in ("-i", f"{n}.wav")]
            joined = "".join(f"[{n + 1}:a]aresample=48000,apad=pad_dur={GAP}[s{n}];" for n in range(len(lines)))
            joined += "".join(f"[s{n}]" for n in range(len(lines))) + f"concat=n={len(lines)}:v=0:a=1,"
        self.box.tell("8. Putting it together with the captions.")
        # The loudness the apps play at, so that they do not turn it down.
        self._ffmpeg("-f", "concat", "-i", "scenes.txt", *sounds, "-filter_complex",
                     f"[0:v]ass=words.ass[v];{joined}loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]",
                     "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", 19, "-pix_fmt", "yuv420p",
                     "-r", RATE, "-ac", 2, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "video.mp4")
        return self.temp / "video.mp4"

    def mix(self, spoken, scenes, frames):
        """Put music and effects under the voice, in mix.wav. Returns whether there is one."""
        if self.music == "none":
            return False
        self.box.tell("7. Making the music and the sounds.")
        starts = [sum(frames[:n]) / RATE for n in range(len(frames))]
        length, own = sum(frames) / RATE, ""
        happens, places = sound.cues(scenes, starts, length)
        chosen = sound.mood(scenes) if self.music == "auto" else self.music
        try:
            if chosen not in (*sound.MUSIC, "effects"):
                self._ffmpeg("-i", self.box._path(chosen), "-vn", "-t", MOST, "-ar", 48000, "-ac", 2, "own.wav")
                chosen, own = "", str(self.temp / "own.wav")
            job = self.temp / "sound.json"
            job.write_text(json.dumps({
                "length": length, "seed": self.topic, "mood": "" if chosen == "effects" else chosen, "own": own,
                "voice": [[str(self.temp / f"{n}.wav"), starts[n]] for n in range(len(spoken))],
                "cues": happens, "places": places}), encoding="utf-8")
            addons.work(self._addon("voice"), "sound", job, self.temp, stopping=self.box.stopping)
        except addons.AddonError as exc:
            self._go_on()
            self.notes.append(f"It has no music, only the voice. {exc}")
            return False
        return True

    def inspect(self, video, expected):
        """Measure the finished video. Raises if it is not fit to post."""
        self.box.tell("9. Checking the finished video.")
        report = self._ffmpeg("-i", video.name, "-vf", "blackdetect=d=0.4:pix_th=0.05", "-af", "volumedetect",
                              "-f", "null", "-")
        size = re.search(r"Video: h264.*?, (\d+x\d+)", report)
        time_ = re.findall(r"time=(\d+):(\d+):([\d.]+)", report)
        loud = re.search(r"mean_volume: (-?[\d.]+) dB", report)
        lasts = int(time_[-1][0]) * 3600 + int(time_[-1][1]) * 60 + float(time_[-1][2]) if time_ else 0
        problems = []
        if not size or size[1] != f"{WIDE}x{HIGH}":
            problems.append("wrong size")
        if abs(lasts - expected) > 0.5:
            problems.append(f"it lasts {lasts:.1f} seconds instead of {expected:.1f}")
        if not loud or float(loud[1]) < -35:
            problems.append("the voice cannot be heard")
        if "black_start" in report:
            problems.append("part of it is black")
        if problems:
            raise ShortError(f"The finished video failed its check: {'; '.join(problems)}.")
        return lasts

    def pack(self, script, video, credits):
        """A folder with the video and everything needed to post it."""
        base, name, number = self.box.folder / "Shorts", slug(script["title"]), 2
        folder = base / name
        while folder.exists():
            folder, number = base / f"{name} ({number})", number + 1
        folder.mkdir(parents=True)
        shutil.move(video, folder / "video.mp4")
        tags = " ".join("#" + re.sub(r"\W", "", t) for t in script["hashtags"] if re.search(r"\w", t))
        post = f"{script['title']}\n\n{script['caption']}\n\n{tags}\n"
        if credits:
            post += "\nPictures:\n" + "\n".join(credits) + "\n"
        (folder / "post.txt").write_text(post, encoding="utf-8")
        (folder / "facts.txt").write_text(self.report(), encoding="utf-8")
        (folder / "script.txt").write_text("\n".join(l["say"] for l in script["lines"]) + "\n", encoding="utf-8")
        return folder

    def make(self, topic, seconds, words, place, voice, look="animated", music="auto", story=False):
        self.music, self.topic, self.story = music, topic, story
        if music not in ("auto", "effects", "none", *sound.MUSIC) and not self.box._path(music).is_file():
            raise ShortError(f"There is no music called {music}. Use auto, {', '.join(sound.MUSIC)}, effects, none, or a file.")
        if story:
            script = self.plan(words) if words else self.tell_story(topic, seconds)
            voice = voice or ("bella" if re.search(r"\b(woman|girl|lady|grandma|she|her)\b", self.hero, re.I) else "puck")
            look = look if look.lower().startswith(("painted", "video:", "photos")) else f"video: {BLOCKS}"
            if look.lower() == "painted":
                look = f"painted: {BLOCKS}"
        elif words:
            script = self.plan(words)
            script = self.check(script, self.research(topic), final=True)
        else:
            facts = self.research(topic)
            before = list(self.notes)
            script = self.check(self.write(topic, seconds, facts), facts)
            if facts and not self.sure:  # Too little of it held up. Once more, without those claims.
                self.notes = before
                script = self.check(self.write(topic, seconds, facts, self.doubts), facts)
        self._go_on()
        lines = [l["say"] for l in script["lines"]]
        spoken = self.speak(lines, voice or "heart")
        self.lasts = {number: v["lasts"] + GAP for number, v in enumerate(spoken)}
        pictures = self.pictures(script["lines"], place, look)
        video = self.edit(lines, spoken, pictures)
        length = self.inspect(video, sum(v["lasts"] + GAP for v in spoken))
        folder = self.pack(script, video, list(dict.fromkeys(c for _, c in pictures if c)))
        return folder, script, length
