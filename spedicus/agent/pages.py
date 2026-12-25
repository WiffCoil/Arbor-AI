"""Make a web page: the model writes the words on small forms, and code does the design.

A small model cannot design a page, but it can say what a page is about and write short texts.
What it builds on, all of it free to use:
- Bootstrap (MIT license): the grid, buttons and basics, in pages/bootstrap.min.css
- UI UX Pro Max (MIT license): colors for 164 kinds of pages, in pages/colors.json. Only sets that are easy
  to read are in it.
- The design rules of Taste (MIT license) and Open Design (Apache License 2.0), in our own words: one clear
  opening, plain words, no invented numbers or praise, no emoji as icons, no purple gradients.
The finished page is one file without scripts, and it loads nothing from the internet.
"""
import base64
import html
import json
import re
from pathlib import Path

from .library import words

HERE = Path(__file__).with_name("pages")
PICTURES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
MOST = 25_000_000  # Bytes of pictures in one page.
SERIF, SANS = "Constantia,'Iowan Old Style',Palatino,Georgia,serif", "'Segoe UI Variable Text','Segoe UI',system-ui,sans-serif"
MOODS = {  # Heading font, text font, how heavy headings are, how round corners are.
    "classic": (SERIF, SANS, 500, "2px"),
    "calm": (SANS, SANS, 500, "10px"),
    "bold": ("'Segoe UI Variable Display','Arial Black',Impact,sans-serif", SANS, 800, "0"),
    "playful": ("'Trebuchet MS',Candara,sans-serif", "Candara,'Segoe UI',system-ui,sans-serif", 700, "22px")}
PARTS = {"points": "3 to 6 things that are on offer or worth knowing", "about": "the story behind it, or who it is for",
         "steps": "how something works, step by step", "prices": "things with their prices, only if the user gave prices",
         "questions": "questions that visitors have, with answers", "contact": "where, when and how to reach them"}
LATER = {"prices": "Prices", "contact": "The address, opening hours, phone and email"}
ROLE = """You write the words of a web page for its owner. Write as a careful person would talk: short, plain, exact.
Name real things instead of praising them. No slogans, no words such as unlock, elevate, seamless, passion or journey, no emoji.
Never invent facts: no prices, numbers, dates, names, addresses, reviews or awards that the owner did not give."""
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]+")


def text(most):
    return {"type": "string", "maxLength": most}


def form(**fields):
    return {"type": "object", "properties": fields, "required": list(fields)}


def rows(most, least=2, **fields):
    return {"type": "array", "minItems": least, "maxItems": most, "items": form(**fields)}


FORMS = {
    "points": form(title=text(60), items=rows(6, 3, name=text(50), text=text(220))),
    "about": form(title=text(60), text=text(700)),
    "steps": form(title=text(60), items=rows(5, 2, name=text(50), text=text(200))),
    "prices": form(title=text(60), items=rows(14, 1, name=text(60), price=text(20), text=text(140))),
    "questions": form(title=text(60), items=rows(6, 2, name=text(100), text=text(320))),
    "contact": form(title=text(60), text=text(240), items=rows(5, 1, name=text(24), text=text(120)))}


class PageError(Exception):
    pass


USUAL = ("Portfolio/Personal", "Magazine/Blog", "Creative Agency", "Non-profit/Charity", "Museum/Gallery", "Local Events & Discovery",
         "Sustainable Energy / Climate Tech", "Restaurant/Food Service")  # For a page that is like nothing in the list.


def kinds(about, most=6):
    """The kinds of page that best fit a description. One that clearly fits comes alone: the model need not guess."""
    sets = json.loads((HERE / "colors.json").read_text(encoding="utf-8"))
    asked = [w[:6] for w in words(about) if w not in {"page", "pages", "landing", "website", "site", "web", "app", "platform", "online", "open"}]
    score = {kind: sum(3 * (w in kind.lower()) + (w in s["words"].lower()) for w in asked) for kind, s in sets.items()}
    best = sorted(sets, key=lambda kind: -score[kind])[:most]
    if score[best[0]] >= 4 and score[best[0]] > score[best[1]]:
        return {best[0]: sets[best[0]]["colors"]}
    return {kind: sets[kind]["colors"] for kind in dict.fromkeys([k for k in best if score[k]] + [k for k in USUAL if k in sets])}


def numbers(value):
    return {n.lstrip("0") for n in re.findall(r"\d+", value)} - {""}  # 7 and 07:00 are the same.


def honest(value, given):
    """Text without emoji and without sentences that hold numbers which the owner never gave."""
    value = EMOJI.sub("", value).replace("\u2014", ", ").replace(" ,", ",")
    kept = [s for s in re.split(r"(?<=[.!?])\s+", value.strip()) if numbers(s) <= given]
    return " ".join(kept).strip()


def clean(kind, part, given):
    """A filled-in form with everything taken out that was made up or said twice, or None if too little is left."""
    if part.get("title", "").lower().strip(" .:") in ("points", "steps", "part", "title"):
        part["title"] = ""  # Our own name for it, not a heading.
    done = {key: honest(value, given) for key, value in part.items() if isinstance(value, str)}
    if "items" in part:
        # A name such as "Step 1" loses only its number.
        done["items"] = [{key: honest(re.sub(r"^\W*(?:step )?\d+[.:)]\s*", "", str(value), flags=re.I), given) for key, value in item.items()}
                         for item in part["items"]]
        done["items"] = [i for i in done["items"] if i["name"] and i.get("price", i["text"])]
        if not done["items"]:
            return None
        if kind == "prices":  # The price stands next to it already.
            done["items"] = [{**i, "text": "" if numbers(i["text"]) & numbers(i["price"]) else i["text"]} for i in done["items"]]
        if kind == "contact":  # So do the address and the hours.
            done["text"] = " ".join(s for s in re.split(r"(?<=[.!?])\s+", done["text"]) if not numbers(s) and "@" not in s)
    return done if done.get("items") or done.get("text") else None


def esc(value):
    return html.escape(value, quote=True)


def link(value):
    """An address or phone number that can be pressed."""
    if found := re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.-]+", value.strip()):
        return f'<a href="mailto:{esc(found[0])}">{esc(value)}</a>'
    if re.fullmatch(r"\+?[\d\s()/.-]{6,}", value.strip()):
        return f'<a href="tel:{re.sub(r"[^0-9+]", "", value)}">{esc(value)}</a>'
    if re.fullmatch(r"(https?://)?(www\.)?[\w-]+(\.[\w-]+)+(/\S*)?", value.strip()):
        return f'<a href="{esc(value if "://" in value else "https://" + value)}">{esc(value)}</a>'
    return esc(value)


def drawn(kind, part, number, picture):
    """One part of the page as HTML. Each kind has a shape of its own, so that the page is not a row of cards."""
    title, items = f"<h2>{esc(part['title'])}</h2>" if part.get("title") else "", part.get("items", [])
    if kind == "about":
        body = "".join(f"<p>{esc(p)}</p>" for p in re.split(r"\n+", part["text"]) if p)
        if picture:
            inside = f'<div class="col-12 md:col-6">{picture}</div><div class="col-12 md:col-6">{title}{body}</div>'
        else:
            inside = f'<div class="col-12 md:col-4">{title}</div><div class="col-12 md:col-7 large">{body}</div>'
        return f'<div class="row g-6">{inside}</div>'
    if kind == "points":
        cells = "".join(f'<div class="col-12 md:col-6 point"><h3>{esc(i["name"])}</h3><p>{esc(i["text"])}</p></div>' for i in items)
        return f'{title}<div class="row g-6">{cells}</div>'
    if kind == "steps":
        return title + "<ol>" + "".join(f'<li><h3>{esc(i["name"])}</h3><p>{esc(i["text"])}</p></li>' for i in items) + "</ol>"
    if kind == "prices":
        lines = "".join(f'<div class="price"><dt>{esc(i["name"])}<small>{esc(i["text"])}</small></dt><dd>{esc(i["price"])}</dd></div>' for i in items)
        return f'<div class="row g-6"><div class="col-12 md:col-4">{title}</div><dl class="col-12 md:col-8">{lines}</dl></div>'
    if kind == "questions":
        return title + "".join(f'<details{" open" if not n else ""}><summary>{esc(i["name"])}</summary><p>{esc(i["text"])}</p></details>'
                               for n, i in enumerate(items))
    lines = "".join(f"<div><dt>{esc(i['name'])}</dt><dd>{link(i['text'])}</dd></div>" for i in items)
    return (f'<div class="row g-6"><div class="col-12 md:col-6">{title}<p class="large">{esc(part.get("text", ""))}</p></div>'
            f'<dl class="col-12 md:col-6 facts">{lines}</dl></div>')


STYLE = """
:root{--main:%s;--on-main:%s;--accent:%s;--on-accent:%s;--back:%s;--ink:%s;--soft:%s;--quiet:%s;--line:%s;--display:%s;--text:%s;--weight:%s;--round:%s}
/* To change the look, change the colors above. The page's words are further down, and Bootstrap is at the end. */
html{scroll-behavior:smooth}
body{margin:0;background:var(--back);color:var(--ink);font:1.0625rem/1.65 var(--text)}
h1,h2,h3{font-family:var(--display);font-weight:var(--weight);line-height:1.12;color:inherit;margin:0 0 .6em;text-wrap:balance}
h1{font-size:clamp(2.5rem,6.2vw,4.8rem);letter-spacing:-.02em;max-width:16ch}
h2{font-size:clamp(1.7rem,3.4vw,2.6rem);letter-spacing:-.01em}
h3{font-size:1.2rem;margin-bottom:.35em}
p{max-width:62ch;margin:0 0 1em}
a{color:inherit;text-underline-offset:.2em}
.top{display:flex;flex-wrap:wrap;gap:.6rem 1.6rem;align-items:baseline;padding-block:1.4rem}
.top b{font:var(--weight) 1.2rem var(--display);margin-right:auto}
.top a{text-decoration:none}.top a:hover{text-decoration:underline}
.opening{padding-block:clamp(3rem,9vw,7.5rem)}
.opening.dark{background:var(--main);color:var(--on-main)}
.large{font-size:1.2rem}
.press{display:inline-block;background:var(--accent);color:var(--on-accent);padding:.8em 1.5em;border-radius:var(--round);font-weight:600;text-decoration:none;margin-top:.8rem}
.press:hover{filter:brightness(1.08)}.press:active{transform:translateY(2px)}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
section{padding-block:clamp(3rem,7vw,6rem)}
section.soft{background:var(--soft)}
section.main{background:var(--main);color:var(--on-main)}
figure{margin:0}figure img{display:block;width:100%%;height:auto;max-height:78vh;object-fit:cover;border-radius:var(--round)}
.point h3{color:var(--ink)}.point p,small{color:var(--quiet)}
ol{list-style:none;counter-reset:n;padding:0;margin:0}
ol li{counter-increment:n;display:grid;grid-template-columns:3.5rem 1fr;padding:1.2rem 0}
ol li::before{content:counter(n);grid-row:span 2;font:var(--weight) 2rem/1 var(--display)}
dl{margin:0}.price{display:flex;justify-content:space-between;gap:1.5rem;padding:.8rem 0;border-bottom:1px solid var(--line)}
dt{font-weight:600}.price small{display:block;font-weight:400}dd{margin:0}.price dd{font-weight:600;white-space:nowrap}
.facts div{margin-bottom:1.1rem}
details{border-bottom:1px solid var(--line);padding:1rem 0}summary{cursor:pointer;font-weight:600;font-size:1.1rem}details p{margin:.7rem 0 0}
.pictures{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%%,280px),1fr));gap:1rem}.pictures img{height:320px}
footer{padding-block:2rem;color:var(--quiet)}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
"""


def render(plan, parts, colors, pictures=()):
    """The whole page as HTML. Pictures are data addresses with a description."""
    mood, shown = MOODS[plan["mood"]], [f'<figure><img src="{src}" alt="{esc(about)}"></figure>' for src, about in pictures]
    first, spare = (shown[:1] or [""])[0], shown[1:]
    menu = [(f"part{n}", part.get("title", "")) for n, (kind, part) in enumerate(parts, 1)]
    goal = next((f"part{n}" for n, (kind, _) in enumerate(parts, 1) if kind == "contact"), menu[0][0] if menu else "")
    words_ = f'<h1>{esc(plan["headline"])}</h1><p class="large">{esc(plan["line"])}</p>' + (
        f'<a class="press" href="#{goal}">{esc(plan["button"])}</a>' if goal and plan["button"] else "")
    opening = (f'<div class="row g-6 align-items-center"><div class="col-12 lg:col-6">{words_}</div><div class="col-12 lg:col-6">{first}</div></div>'
               if first else words_)
    middle = []
    for n, (kind, part) in enumerate(parts, 1):
        look = "main" if kind == "contact" and first else "soft" if n % 2 == 0 else ""
        picture = spare.pop(0) if kind == "about" and spare else ""
        middle.append(f'<section id="part{n}" class="{look}"><div class="container">\n{drawn(kind, part, n, picture)}\n</div></section>')
        if spare and (n == 1 or n == len(parts)):
            middle.append(f'<section><div class="container pictures">{"".join(spare)}</div></section>')
            spare = []
    return (f'<!DOCTYPE html>\n<html lang="{esc(plan["language"])}">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n'
            f'<title>{esc(plan["name"])}</title>\n<meta name="description" content="{esc(plan["line"])}">\n<style>'
            + STYLE % (*colors, *(str(m) for m in mood)) + "</style>\n</head>\n<body>\n"
            f'<header class="container top"><b>{esc(plan["name"])}</b>' + "".join(f'<a href="#{to}">{esc(name)}</a>' for to, name in menu if 0 < len(name) < 26)
            + f'</header>\n<main>\n<div class="opening{"" if first else " dark"}"><div class="container">{opening}</div></div>\n' + "\n".join(middle)
            + f'\n</main>\n<footer class="container">{esc(plan["name"])}</footer>\n<style>/* '
            "The part below is Bootstrap, MIT license, https://getbootstrap.com */\n" + (HERE / "bootstrap.min.css").read_text(encoding="utf-8")
            + "</style>\n</body>\n</html>\n")


def make(box, about, mood="", pictures=()):
    """Returns (the plan, the page as HTML, what to tell the user)."""
    loaded, total = [], 0
    for path in pictures:
        kind = PICTURES.get(path.suffix.lower())
        if not kind or not path.is_file():
            raise PageError(f"There is no jpg, png or webp picture at {path}")
        total += path.stat().st_size
        if total > MOST:
            raise PageError(f"The pictures are more than {MOST // 1_000_000} MB together. Use fewer or smaller ones.")
        loaded.append((f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}", re.sub(r"[_\W]+", " ", path.stem).strip()))
    choice, given, notes = kinds(about), numbers(about), []
    box.tell("Planning the page.")
    plan = box.asker(ROLE, f"The owner asks for this page:\n{about}\n\nPlan it. kind: what it is closest to. mood: how it should feel. "
                     "language: the language to write in, such as en. name: what it is called. headline: what it is, in at most 9 words. "
                     "line: one sentence with the next most useful fact. button: 2 to 4 words that say what a visitor does next. "
                     "parts: 3 to 5 different parts, in the order a visitor needs them:\n" + "\n".join(f"- {k}: {v}" for k, v in PARTS.items()),
                     form(kind={"type": "string", "enum": list(choice)}, mood={"type": "string", "enum": list(MOODS)},
                          language={"type": "string", "maxLength": 5}, name=text(50), headline=text(90), line=text(200), button=text(30),
                          parts={"type": "array", "minItems": 3, "maxItems": 5, "items": {"type": "string", "enum": list(PARTS)}}), steady=False)
    plan["mood"] = mood if mood in MOODS else plan["mood"] if plan["mood"] in MOODS else "calm"
    plan["language"] = plan["language"] if re.fullmatch(r"[a-z]{2}(-[A-Za-z]{2})?", plan["language"]) else "en"
    for key in ("name", "headline", "line", "button"):
        plan[key] = honest(plan[key], given)
    plan["name"] = plan["name"] or "Page"
    plan["headline"] = plan["headline"].rstrip(".") or plan["name"]
    chosen = [p for p in dict.fromkeys(plan["parts"]) if p in PARTS and (p != "prices" or given)]
    parts = []
    for n, kind in enumerate(chosen, 1):
        box.tell(f"Writing part {n} of {len(chosen)}: {kind}.")
        so_far = "\n".join(f"{k}: {json.dumps(p, ensure_ascii=False)[:500]}" for k, p in parts)
        part = clean(kind, box.asker(ROLE, f"The owner asks for this page:\n{about}\n\nHeadline: {plan['headline']}\n"
                               + (f"Written so far, do not repeat it:\n{so_far}\n" if so_far else "")
                               + f"\nNow write the part '{kind}': {PARTS[kind]}. Write in this language: {plan['language']}. "
                               "Leave out what the owner did not tell you. title: a heading for visitors, in a few words that say something about "
                               f"this page, not '{kind}'." + ("".join(f" {what} come in another part, so do not give them here."
                                                                   for other, what in LATER.items() if other in chosen and other != kind)),
                               FORMS[kind], steady=False), given)
        if part:
            parts.append((kind, part))
        else:
            notes.append(f"The part '{kind}' was left out, because the model had to make things up for it. Give those facts to have it added.")
    if not parts:
        raise PageError("Too little is known to fill a page. Ask the user what should be on it.")
    return plan, render(plan, parts, choice.get(plan["kind"]) or next(iter(choice.values())), loaded), notes
