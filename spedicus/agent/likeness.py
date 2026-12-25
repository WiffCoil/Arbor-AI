"""Find out online what somebody or something looks like, so that a picture of it can be drawn.

A small model does not know most characters, and the picture model knows even fewer names. So a real picture is looked up and
the picture model gets it to look at, with a description in words. Characters from anime, manga and games come from MyAnimeList
(through Jikan, its free public reader), everything else from Wikipedia, and what neither knows from a picture search and the
first pages that a search finds. Any site can be down or refuse, so each place offers several and the first good one is taken.
"""
import html
import json
import re
from urllib.parse import quote, quote_plus, urljoin

from . import web

JIKAN = "https://api.jikan.moe/v4/characters"
WIKIPEDIA = ("https://en.wikipedia.org/w/api.php?action=query&format=json&generator=search&gsrlimit=4&prop=pageimages|extracts|description"
             "&exintro=1&explaintext=1&exchars=500&exlimit=4&piprop=thumbnail&pithumbsize=768&pilicense=any&gsrsearch=")
KINDS = ("image/jpeg", "image/png", "image/webp")
# How Wikipedia writes about people who are alive or were.
PERSON = re.compile(r"\bborn\b[^)]{0,60}\d{4}|\(\s*(c\. )?\d{3,4}\s*[–-]\s*(c\. )?\d{2,4}\s*\)|\d{4}\s*[–-]\s*(\d{1,2} \w+ |\w+ \d{1,2}, )\d{4}\)")
PICTURES = "https://www.bing.com/images/search?adlt=strict&form=HDRSC2&q="
TRIES = 8  # Pictures to download, at most.
LOOKS = 3  # Pictures to look at, at most.
SMALL = {"the", "of", "from", "in", "a", "an", "and", "on", "to", "no"}
LOOK = {"type": "object", "additionalProperties": False, "required": ["a_real_person", "b_looks", "c_several"], "properties": {
    "a_real_person": {"type": "boolean"}, "b_looks": {"type": "string", "maxLength": 420}, "c_several": {"type": "boolean"}}}
QUESTION = """This picture was found online for: {}.
- "a_real_person": true only if it is a photo of a real human being. A drawing, a character, an animal, a thing or a place is false.
- "b_looks": describe what can be seen of it, for a painter who cannot see the picture, in at most 50 words: hair and its color, eyes, face, \
clothes and their colors, what it carries. For a thing or place: its form, colors and parts. No names, no story, nothing about the background.
- "c_several": true if it shows a group or several different characters, false if it shows one."""
NAMED = {"type": "object", "additionalProperties": False, "required": ["a_shows", "b_title", "c_name"], "properties": {
    "a_shows": {"type": "string", "maxLength": 80}, "b_title": {"type": "string", "maxLength": 60}, "c_name": {"type": "string", "maxLength": 60}}}
WHO = """A picture is described like this: "{}"
The person who wants it said: "{}"
- "a_shows": who or what the picture is mainly of, in a few words.
- "b_title": the title of the anime, game, film, series or book that this character is from. Write "none" if it is from none.
- "c_name": the name of that one character, person, building, place or product, as it stands in an encyclopedia. \
Write "none" for any cat, any knight or anything else without a name."""

SCENE = {"type": "object", "additionalProperties": False, "required": ["a_scene"], "properties": {"a_scene": {"type": "string", "maxLength": 500}}}
AGAIN = """A painter will paint {0} and has a real picture of {0} to look at: {1}
Somebody who does not know how {0} looks described the new picture like this: "{2}"
The person who wants it said: "{3}"
Write the description again in "a_scene", in one to three sentences. Keep what {0} does, the place, the light, the style and any words in quotes. \
Leave out everything about hair, eyes, face, clothes, colors and form of {0}, except a change that the person asked for."""


class LikenessError(Exception):
    pass


def named(box, prompt):
    """(name, what it is from) of the character or known thing that a picture is to show, or two empty texts. A small model
    forgets to look things up, so this is asked every time. It names things well, but chooses badly from a list of kinds."""
    seen = box.asker("You read a description of a picture and fill in a form about it.",
                     WHO.format(" ".join(prompt.split())[:600], " ".join(box.asked.split())[:600]), NAMED)
    name, title = ("" if seen[key].strip(" .").lower() in ("none", "") else seen[key].strip() for key in ("c_name", "b_title"))
    if not words(name) & words(f"{prompt} {box.asked}"):  # Not something that it made up.
        return "", ""
    return name, title


def scene(box, name, looks, prompt):
    """The description of a new picture without wrong guesses about how somebody looks, which the painter would mix with the real look."""
    if not looks or not box.asker:
        return prompt
    try:
        new = box.asker("You correct the description of a picture.", AGAIN.format(name, looks, prompt.replace('"', "'"), " ".join(box.asked.split())[:600]), SCENE)["a_scene"].strip()
    except RuntimeError:  # No usable answer.
        return prompt
    if len(new) <= 10:
        return prompt
    lost = [text for text in re.findall(r'"([^"]+)"', prompt) if text.lower() not in new.lower()]
    return new + "".join(f' It has the words "{text}" on it.' for text in lost)


def words(text):
    return set(re.findall(r"\w+", text.lower())) - SMALL


def _anime(name, source):
    """Gives (title, address of the picture, address of the page) of each character that fits."""
    found = json.loads(web.patient_fetch(f"{JIKAN}?q={quote_plus(name)}&order_by=favorites&sort=desc&limit=5")[2]).get("data") or []
    for one in found:
        known = words(" ".join([one.get("name") or "", *(one.get("nicknames") or [])]))
        if not words(name) & known:
            continue
        if source:  # Many share a name. The right one is in what the user named.
            more = json.loads(web.patient_fetch(f"{JIKAN}/{int(one['mal_id'])}/full")[2])["data"]
            titles = words(" ".join(x[kind]["title"] for kind in ("anime", "manga") for x in more.get(kind) or []) + " " + (more.get("about") or "")[:300])
            if len(words(source) & titles) * 2 < len(words(source)):
                continue
        address = ((one.get("images") or {}).get("jpg") or {}).get("image_url") or ""
        if address and "questionmark" not in address:
            yield one["name"], address, one.get("url") or ""


def _wikipedia(name, source, draw=True):
    pages = json.loads(web.fetch(WIKIPEDIA + quote_plus(f"{name} {source}".strip()))[2]).get("query", {}).get("pages", {})
    for page in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        picture = (page.get("thumbnail") or {}).get("source")
        if not picture or not words(name) & words(page["title"]):
            continue
        if draw and (PERSON.search(page.get("description") or "") or PERSON.search((page.get("extract") or "")[:300])):
            raise LikenessError(f"{page['title']} is a real person. Spedicus does not make made-up pictures from photos of real people. "
                                "Describe somebody in words instead.")
        yield page["title"], picture, "https://en.wikipedia.org/wiki/" + quote(page["title"].replace(" ", "_"))


def _pictures(name, source):
    """A search for pictures, with its filter for adult ones on. Each is tried where it is, and then as the small copy that the search has."""
    page = web.patient_fetch(PICTURES + quote_plus(f"{name} {source}".strip()))[2]
    for found in re.findall(r'\bm="(\{&quot;[^"]*\})"', page)[:20]:
        one = json.loads(html.unescape(found))
        title, small = html.unescape(one.get("t") or ""), one.get("turl") or ""
        if not words(name) & words(title) or "explicit" in small or "//storage.googleapis.com/" in one.get("purl", ""):  # Those pages are advertising.
            continue
        # Its main address has the same copies. Only now, because the old address says which ones are for adults.
        for address in (one.get("murl"), re.sub(r"^https?://[\w.]+\.bing\.net/", "https://www.bing.com/", small)):
            if address:
                yield title, address, one.get("purl") or ""


def _anywhere(name, source):
    """The picture that a page about it shows when somebody shares a link to it."""
    for title, address, _ in web.search(f"{name} {source}".strip())[1][:4]:
        if not words(name) & words(title):
            continue
        try:
            page = web.fetch(address)[2]
        except web.WebError:
            continue  # The next page.
        tag = re.search(r"<meta[^>]+(?:property|name)=[\"'](?:og:image|twitter:image)[\"'][^>]*>", page, re.I)
        shown = tag and re.search(r"content=[\"']([^\"']+)", tag[0], re.I)
        if shown:
            yield title, urljoin(address, html.unescape(shown[1])), address


def find(box, name, source="", draw=True, character=True):
    """Returns (picture, its title, where it is from, how it looks in words). draw: whether something is made from it, or it is only shown.
    character: whether it may be one from an anime."""
    if not box.online:
        raise LikenessError("Spedicus was started offline, so it cannot look anything up.")
    name, source = " ".join(name.split()), " ".join(source.split())
    before, _, after = name.partition(" from ")  # "Asuna from Sword Art Online", although there is a place for that.
    if words(before) and after:
        name, source = before, source or after
    if not words(name):
        raise LikenessError("Say who or what to look up.")
    box.tell(f"Looking up online what {name} looks like.")
    trouble, tries, seen, spare, people = [], 0, set(), None, False
    for place, ask in (*([("MyAnimeList", _anime)] if character else []), ("Wikipedia", lambda *what: _wikipedia(*what, draw)), ("Picture search", _pictures), ("Search", _anywhere)):
        if tries >= TRIES:
            break
        try:
            for title, address, page in ask(name, source):
                if box.stopping.is_set():
                    raise RuntimeError("Stopped by the user.")
                if tries >= TRIES:
                    break
                if (title, page) in seen:  # It has this one, only not as the small copy.
                    continue
                tries += 1
                try:
                    picture = web.download(address, KINDS)
                except web.WebError as exc:
                    trouble.append(f"{place}: {exc}")
                    continue
                seen.add((title, page))
                if not (draw and box.judge):
                    return picture, title, page, ""
                look = box.judge(picture, QUESTION.format(f"{title}, {source}".strip(", ")), LOOK)
                looks = " ".join(str(look.get("b_looks") or "").split())  # Empty if this model cannot see.
                if look.get("a_real_person"):
                    people = True
                elif not look.get("c_several"):
                    return picture, title, page, looks
                else:
                    spare = spare or (picture, title, page, looks)
                if len(seen) == LOOKS:
                    tries = TRIES
        except (web.WebError, ValueError, KeyError, TypeError) as exc:
            trouble.append(f"{place}: {exc}")
    if spare:
        return spare
    if people:
        raise LikenessError(f"The pictures found for {name} are photos of a real person. Spedicus does not make made-up pictures from those.")
    raise LikenessError(f"No picture of {name} was found online. " + (" ".join(dict.fromkeys(trouble)) or "Check the spelling, or say what it is from."))
