"""How-to guides that Spedicus can look up.

guides.json lists about 1,200 guides from Agentic Awesome Skills (https://github.com/sickn33/agentic-awesome-skills,
MIT license): those marked safe that need no paid service. A guide itself is fetched when it is needed, always the
version that this list was made from. Guides were written by strangers, so a reader without tools turns
one into a few steps. Whatever orders are in it, Spedicus never sees them.
"""
import json
import math
import re
import urllib.error
import urllib.request
from pathlib import Path

from .library import relevant, words

FROM = "https://raw.githubusercontent.com/sickn33/agentic-awesome-skills/c0e36876e87bf399b51a19adbfd9fb903f864b9d/skills/"
ROLE = """You turn a guide into advice for one task. Use only what the guide says and what fits the task.
Leave out everything about AI tools, installing the guide itself, and other guides. The reader sees only what you write: leave out steps that need \
the guide's own scripts, files or tables, and give the numbers themselves. Write short, exact steps in plain words."""
SHAPE = {"type": "object", "required": ["fits", "steps", "mistakes"], "properties": {
    "fits": {"type": "boolean"},
    "steps": {"type": "array", "maxItems": 10, "items": {"type": "string", "maxLength": 320}},
    "mistakes": {"type": "array", "maxItems": 5, "items": {"type": "string", "maxLength": 200}}}}


class GuideError(Exception):
    pass


def root(word):
    """Cats and cat, or planning and plan, are the same word here."""
    return re.sub(r"(?<=\w{4})(?:ning|ing|s)$", "", word)


def search(task, most=5):
    """The guides that best fit a task: [(name, what it is about)]."""
    guides = json.loads(Path(__file__).with_name("guides.json").read_text(encoding="utf-8"))
    texts = [({root(w) for w in words(re.sub(r"[-/]", " ", name))}, {root(w) for w in words(about)}) for name, about in guides]
    score = [0.0] * len(guides)
    for word in words(task):
        hits = [n for n, (name, about) in enumerate(texts) if root(word) in name | about]
        for n in hits:  # A rare word says more than one that is in half of the guides.
            score[n] += math.log(len(guides) / len(hits)) * (2.5 if root(word) in texts[n][0] else 1)
    best = sorted(range(len(guides)), key=lambda n: -score[n])[:most]
    return [tuple(guides[n]) for n in best if score[n] > 3]


def fetch(name):
    try:
        with urllib.request.urlopen(urllib.request.Request(FROM + name + "/SKILL.md", headers={"User-Agent": "Spedicus"}), timeout=20) as reply:
            return reply.read(400_000).decode("utf-8", "replace")
    except (OSError, urllib.error.URLError) as exc:
        raise GuideError(f"The guide could not be fetched: {exc}") from exc


def look_up(box, task):
    """Steps for a task from the guide that fits it best: (its name, steps, mistakes, other guides)."""
    found = search(task)
    if not found:
        raise GuideError("No guide fits this. Use web_search.")
    for name, _ in found[:2]:
        if box.stopping.is_set():
            break
        box.tell(f"Reading the guide {name}.")
        guide = relevant(fetch(name), task, 14000)
        advice = box.asker(ROLE, f"The task: {task}\nDoes the guide help with it (fits)? If so, which steps to take, and which mistakes to avoid?",
                           SHAPE, notes=guide)
        if advice["fits"] and advice["steps"]:
            return name, advice["steps"], advice["mistakes"], [n for n, _ in found if n != name]
    raise GuideError("No guide fits this well. Use web_search.")
