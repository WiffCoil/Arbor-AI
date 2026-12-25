import json
import os
import shutil
import unicodedata
from unittest import mock

from spedicus.agent import art, cartoon, explain, shorts, web
from tests.test_agent import Base

LINES = [{"say": "Your chocolate begins on a tree.", "show": "cocoa tree"}, {"say": "A farmer dries the beans for 7 days.", "show": "beans"},
         {"say": "Then it melts.", "show": "chocolate"}]
SHOT = {"a_picture": "It happens.", "b_place": "farm", "c_night": False, "d_who": "farmer", "e_does": "holds", "f_feels": "happy", "g_thing": "nothing",
        "h_thing_does": "sits", "i_thing_feels": "calm", "j_size": "big", "k_camera": "push in", "l_word": "beans", "m_shout": "WOW"}


class ExplainTests(Base):
    def film(self, props=(["\U0001f36b", "\U0001f333"], ["\U0001fad8", "\U0001f468"], ["\U0001f36b"])):
        self.asked = []

        def ask(role, request, shape, **more):
            self.asked.append((role, request))
            if shape is explain.PROPS:
                return {"lines": [list(p) for p in props]}
            if shape is explain.KIND:
                return {"kind": explain.FILMS["body"]["kind"]}
            self.assertNotIn("hugs", shape["properties"]["e_does"]["enum"])
            self.assertNotIn("talks", shape["properties"]["h_thing_does"]["enum"])
            return dict(SHOT)
        temp = self.root / "temp"
        temp.mkdir(exist_ok=True)
        film = explain.Film(self.box, ask, None, temp)
        film.drawn, film.topic, film.box.tell = {}, "chocolate", lambda text: None
        self.box.online = True
        return film

    def test_real_things_are_the_props(self):
        film, lines = self.film(), [{**l, "who": "narrator"} for l in LINES]
        with mock.patch.object(web, "download", lambda address, kinds: b"<svg/>"):
            cast = film.props(lines)
        self.assertEqual(list(cast), ["chocolate bar", "deciduous tree", "beans"])  # People act, so they are no props.
        self.assertTrue(film.drawn["beans"]["art"].startswith("data:image/svg+xml;base64,"))
        shots = film.direct(lines, cast)
        self.assertEqual([s["thing"] for s in shots], ["chocolate bar", "beans", "chocolate bar"])  # What the line is about, whatever was chosen.
        self.assertEqual([s["shout"] for s in shots], ["", "7", ""])  # Numbers can be read as well.
        self.assertEqual(shots[2]["thing_does"], "melts")
        self.assertEqual({s["who"] for s in shots}, {"farmer"})
        self.assertIn("explain something true", self.asked[-1][0])

    def test_the_films_to_learn_from_fit_the_form(self):
        shape = cartoon.shot_form(["thing"], people=explain.PEOPLE, acts=explain.ACTS, moves=explain.MOVES)
        for film in explain.FILMS.values():
            for say, *row in film["lines"]:
                made = dict(zip(shape["required"], row, strict=True))
                self.assertIn(made["l_word"], say.lower())
                for name, choice in shape["properties"].items():
                    self.assertTrue(name == "g_thing" or "enum" not in choice or made[name] in choice["enum"], (say, name, made[name]))
                self.assertTrue(made["g_thing"] == "nothing" or unicodedata.lookup(made["g_thing"].upper()))

    def test_the_film_that_is_most_like_it_is_the_example(self):
        film = self.film()
        with mock.patch.object(shorts.Line, "script", lambda self, *args: self.like):
            self.assertIn("goes off like a whale", film.script("why we hiccup", 30))
        self.assertEqual(film.shown, explain.FILMS["body"]["lines"])

    def test_nothing_is_shown_that_could_not_be_fetched(self):
        film, lines = self.film(), [{**l, "who": "narrator"} for l in LINES]
        with mock.patch.object(web, "download", side_effect=web.WebError("no")):
            cast = film.props(lines)
        self.assertEqual((cast, film.drawn), ({}, {}))
        self.assertEqual([s["thing"] for s in film.direct(lines, cast)], [""] * 3)

    def test_the_real_thing(self):
        """Installs the stage, the voice and the editor, so it needs the internet, and films three lines."""
        answers = {id(shorts.CLAIM): {"copied": "Tea is old. People drink it hot, or cold.", "extra": "nothing", "right": True},
                   id(shorts.SHOTS): {"title": "Tea", "caption": "Cap.", "hashtags": ["tea time"], "show": ["tea"]},
                   id(explain.KIND): {"kind": explain.FILMS["making"]["kind"]},
                   id(explain.PROPS): {"lines": [["\u2615"], ["\U0001f375", "\U0001f9ca"]]}}
        self.film()
        self.box.library.add("Tea", "Tea is old. People drink it hot, or cold.")
        self.box.rest = lambda: None

        def ask(role, request, shape, **more):
            if id(shape) in answers:
                return json.loads(json.dumps(answers[id(shape)]))
            return dict(SHOT) if "a_picture" in shape["required"] else {**dict.fromkeys(shape["required"], "tea"), "fits": True, "yes": False}
        self.box.asker, self.box.judge = ask, None
        with mock.patch.object(web, "search", side_effect=web.WebError("no")), mock.patch.object(web, "read", side_effect=web.WebError("no")):
            text = self.ok("make_short", topic="tea", script="Tea is old. People drink it hot, or cold.")
        folder = self.box.folder / "Shorts" / "Tea"
        self.assertGreater((folder / "video.mp4").stat().st_size, 200_000)
        if os.environ.get("SPEDICUS_SAMPLE"):  # So that a person can look at it.
            shutil.copy(folder / "video.mp4", os.environ["SPEDICUS_SAMPLE"])
        post = (folder / "post.txt").read_text(encoding="utf-8")
        self.assertIn(cartoon.MADE_BY, post)
        self.assertIn(art.CREDIT, post)
        self.assertEqual((folder / "script.txt").read_text(encoding="utf-8").splitlines()[-1], cartoon.ENDING)
        self.assertNotIn("could not be reached", text)
