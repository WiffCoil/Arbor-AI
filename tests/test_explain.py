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
        film.drawn, film.topic, film.named, film.box.tell = {}, "chocolate", set(), lambda text: None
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
        shape = cartoon.shot_form(["thing"], people=explain.PEOPLE, acts=explain.ACTS, moves=explain.MOVES, places=explain.PLACES)
        for film in explain.FILMS.values():
            for say, *row in film["lines"]:
                made = dict(zip(shape["required"], row, strict=True))
                self.assertIn(made["l_word"], say.lower())
                for name, choice in shape["properties"].items():
                    self.assertTrue(name == "g_thing" or "enum" not in choice or made[name] in choice["enum"], (say, name, made[name]))
                self.assertTrue(made["g_thing"] == "nothing" or unicodedata.lookup(made["g_thing"].upper()))

    def test_the_film_that_is_most_like_it_is_the_example(self):
        film = self.film()
        with mock.patch.object(shorts.Line, "script", lambda self, *args: {"title": "Hiccups", "lines": [{"say": self.like}]}), mock.patch.object(film, "covered"):
            self.assertIn("goes off like a whale", film.script("why we hiccup", 30)["lines"][0]["say"])
        self.assertEqual(film.shown, explain.FILMS["body"]["lines"])

    def test_a_beginning_and_an_end_that_say_nothing_new(self):
        film, lines = self.film(), [{"say": s, "show": "beans"} for s in ("A bitter bean becomes chocolate.", "Farmers dry it for 7 days.", "Then it is ground.")]
        film.question, film.checked = "How does a bitter bean become chocolate?", [(l["say"], {"ok": True, "copied": l["say"]}) for l in lines]
        says = iter(["If you", "If you bite into a fresh bean, it tastes so bitter that you spit it out.", "If you dry a bitter bean for 7 days, it becomes chocolate one day.",
                     "And that's how a bitter bean becomes chocolate."])
        film.ask = lambda *args, **more: {"say": next(says)}
        film.confirm = lambda say, known: {"ok": "spit" not in say, "copied": known}
        script = {"lines": lines}
        film.frame(script)
        self.assertEqual([l["say"] for l in script["lines"]], ["If you dry a bitter bean for 7 days, it becomes chocolate one day.", "A bitter bean becomes chocolate.",
                         "Farmers dry it for 7 days.", "Then it is ground.", "And that's how a bitter bean becomes chocolate."])
        film.ask = lambda *args, **more: {"say": "And that's how the best chocolate of Belgium is made."}
        film.frame(script)
        self.assertEqual(len(script["lines"]), 5)

    def test_the_words_on_the_first_picture_come_from_the_film(self):
        film = self.film()
        for made, shown in ((("never", "eat the bean!"), ["NEVER", "EAT THE BEAN"]), (("deadly", "bean"), None), (("", "bean"), None), (("bean " * 5, "bean"), None)):
            film.ask = lambda *args, made=made: dict(zip(("a_top", "b_bottom"), made))
            self.assertEqual(film.covered("Why should nobody eat a raw bean?", "It is bitter."), shown)

    def test_what_is_inside_is_cut_open_and_gets_its_name(self):
        film = self.film()
        cast = {"chestnut": {"alive": False, "looks": "chestnut"}}
        line = {"say": "Inside the pod are forty beans under the soil.", "show": "pod", "who": "narrator", "props": ["chestnut"]}
        shot = film.shot({**SHOT, "g_thing": "chestnut", "m_shout": ""}, line, cast, None)
        self.assertEqual([shot[k] for k in ("thing_does", "does", "label", "place")], [explain.CUT, "points", "pod", "under the ground"])
        self.assertEqual(film.shot({**SHOT, "g_thing": "chestnut", "m_shout": ""}, line, cast, None)["label"], "")  # Once is enough.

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
