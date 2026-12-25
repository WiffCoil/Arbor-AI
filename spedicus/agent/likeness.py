"""Find out online what somebody or something looks like, so that a picture of it can be drawn.

A small model does not know most characters, and the picture model knows even fewer names. So a real picture is looked up and
the picture model gets it to look at, with a description in words. Characters from anime, manga and games come from MyAnimeList
(through Jikan, its free public reader), everything else from Wikipedia, and what neither knows from the first pages that a
search finds.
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
SMALL = {"the", "of", "from", "in", "a", "an", "and", "on", "to", "no"}
LOOK = {"type": "object", "additionalProperties": False, "required": ["a_real_person", "b_looks"], "properties": {
    "a_real_person": {"type": "boolean"}, "b_looks": {"type": "string", "maxLength": 420}}}
QUESTION = """This picture was found online for: {}.
- "a_real_person": true only if it is a photo of a real human being. A drawing, a character, an animal, a thing or a place is false.
- "b_looks": describe what can be seen of it, for a painter who cannot see the picture, in at most 50 words: hair and its color, eyes, face, \
clothes and their colors, what it carries. For a thing or place: its form, colors and parts. No names, no story, nothing about the background."""
NAMED = {"type": "object", "additionalProperties": False, "required": ["a_shows", "b_title", "c_name"], "properties": {
    "a_shows": {"type": "string", "maxLength": 80}, "b_title": {"type": "string", "maxLength": 60}, "c_name": {"type": "string", "maxLength": 60}}}
WHO = """A picture is described like this: "{}"
The person who wants it said: "{}"
- "a_shows": who or what the picture is mainly of, in a few words.
- "b_title": the title of the anime, game, film, series or book that this character is from. Write "none" if it is from none.
- "c_name": the name of that one character, person, building, place or product, as it stands in an encyclopedia. \
Write "none" for any cat, any knight or anything else without a name."""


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


def words(text):
    return set(re.findall(r"\w+", text.lower())) - SMALL


def _anime(name, source):
    """(title, address of the picture, address of the page) of a character, or None."""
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
            return one["name"], address, one.get("url") or ""
    return None


def _wikipedia(name, source, draw=True):
    pages = json.loads(web.patient_fetch(WIKIPEDIA + quote_plus(f"{name} {source}".strip()))[2]).get("query", {}).get("pages", {})
    for page in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        picture = (page.get("thumbnail") or {}).get("source")
        if not picture or not words(name) & words(page["title"]):
            continue
        if draw and (PERSON.search(page.get("description") or "") or PERSON.search((page.get("extract") or "")[:300])):
            raise LikenessError(f"{page['title']} is a real person. Spedicus does not make made-up pictures from photos of real people. "
                                "Describe somebody in words instead.")
        return page["title"], picture, "https://en.wikipedia.org/wiki/" + quote(page["title"].replace(" ", "_"))
    return None


def _anywhere(name, source):
    """The picture that a page about it shows when somebody shares a link to it."""
    for title, address, _ in web.search(f"{name} {source}".strip())[1][:4]:
        if not words(name) & words(title):
            continue
        try:
            page = web.fetch(address)[2]
            tag = re.search(r"<meta[^>]+(?:property|name)=[\"'](?:og:image|twitter:image)[\"'][^>]*>", page, re.I)
            shown = tag and re.search(r"content=[\"']([^\"']+)", tag[0], re.I)
            if shown:
                shown = urljoin(address, html.unescape(shown[1]))
                web.download(shown, KINDS)
                return title, shown, address
        except web.WebError:
            continue  # The next page.
    return None


def find(box, name, source="", draw=True):
    """Returns (picture, its title, where it is from, how it looks in words). draw: whether something is made from it, or it is only shown."""
    if not box.online:
        raise LikenessError("Spedicus was started offline, so it cannot look anything up.")
    name, source = " ".join(name.split()), " ".join(source.split())
    before, _, after = name.partition(" from ")  # "Asuna from Sword Art Online", although there is a place for that.
    if words(before) and after:
        name, source = before, source or after
    if not words(name):
        raise LikenessError("Say who or what to look up.")
    box.tell(f"Looking up online what {name} looks like.")
    trouble = []
    for place, ask in (("MyAnimeList", _anime), ("Wikipedia", lambda *what: _wikipedia(*what, draw)), ("A search", _anywhere)):
        try:
            got = ask(name, source)
            if got:
                title, address, page = got
                picture = web.download(address, KINDS)
                break
        except (web.WebError, ValueError, KeyError, TypeError) as exc:
            trouble.append(f"{place}: {exc}")
    else:
        raise LikenessError(f"No picture of {name} was found online. " + (" ".join(trouble) or "Check the spelling, or say what it is from."))
    looks = ""
    if draw and box.judge:
        seen = box.judge(picture, QUESTION.format(f"{title}, {source}".strip(", ")), LOOK)
        if seen.get("a_real_person"):
            raise LikenessError(f"The picture found for {name} is a photo of a real person. Spedicus does not make made-up pictures from those.")
        looks = " ".join(str(seen.get("b_looks") or "").split())  # Empty if this model cannot see.
    return picture, title, page, looks
