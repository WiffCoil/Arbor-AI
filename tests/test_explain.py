import json
import os
import re
import shutil
import subprocess
import unicodedata
from unittest import mock, skipUnless

from spedicus.agent import art, cartoon, explain, shorts, web
from tests.test_agent import Base

LINES = [{"say": "Your chocolate begins on a tree.", "show": "cocoa tree"}, {"say": "A farmer dries the beans for 7 days.", "show": "beans"},
         {"say": "Then it melts.", "show": "chocolate"}]
SHOT = {"a_picture": "It happens.", "b_place": "farm", "c_night": False, "d_who": "farmer", "e_does": "holds", "f_feels": "happy", "g_thing": "nothing",
        "h_thing_does": "sits", "i_thing_feels": "calm", "j_size": "big", "k_camera": "push in", "l_word": "beans", "m_shout": "WOW"}


class ExplainTests(Base):
    def film(self, props=(["\U0001f36b", "\U0001f968"], ["\U0001fad8", "\U0001f468"], ["\U0001f36b"])):
        self.asked = []

        def ask(role, request, shape, **more):
            self.asked.append((role, request))
            if shape is explain.PROPS:
                return {"lines": [list(p) for p in props]}
            if shape is explain.KIND:
                return {"kind": explain.FILMS["body"]["kind"]}
            if shape is explain.LIVES:
                return {"b_home": "kitchen"}
            self.assertNotIn("hugs", shape["properties"]["e_does"]["enum"])
            self.assertNotIn("talks", shape["properties"]["h_thing_does"]["enum"])
            return dict(SHOT)
        temp = self.root / "temp"
        temp.mkdir(exist_ok=True)
        film = explain.Film(self.box, ask, None, temp)
        film.drawn, film.topic, film.named, film.words, film.box.tell = {}, "chocolate", set(), mock.Mock(learn=lambda word, about: None), lambda text: None
        self.box.online = True
        return film

    def test_real_things_are_the_props(self):
        film, lines = self.film(), [{**l, "who": "narrator"} for l in LINES]
        with mock.patch.object(web, "download", lambda address, kinds: b"<svg/>"):
            cast = film.props(lines)
        self.assertEqual(list(cast), ["chocolate bar", "cocoa pod", "beans"])  # People act, so they are no props. No line says pretzel.
        self.assertEqual(list(film.drawn), [])  # All of them stand on the stage in 3D.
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

    def story(self, says, fine, again="Workers roast them until they smell sweet and turn brown.", steps=("The beans dry.",) * 4):
        """A film that is told, where only the lines in `fine` hold up. Returns the script and what was asked."""
        film, asked = self.film(), []
        film.sources = film.whole = [("Cocoa, https://example.org", "Farmers dry the beans in the sun for seven days. Then they are packed in bags and shipped.")]

        def ask(role, request, shape, **more):
            asked.append(request)
            if shape is None:
                return "\n".join(f"{n}. {say}" for n, say in enumerate(says, 1))
            if "b_steps" in shape["properties"]:
                return {"a_question": "How is chocolate made?", "b_steps": list(steps), "c_surprise": "The beans are bitter.", "d_moment": "You bite into a cocoa bean, and it is bitter."}
            if "a_shows" in shape["properties"]:
                return {"a_shows": ["beans"] * shape["properties"]["a_shows"]["maxItems"], "d_title": "A sweet lie", "e_post": "Made up.", "f_hashtags": ["a"] * 3}
            if shape is shorts.LINE:
                return {"say": again, "show": "beans"}
            line = request.split('Sentence: "')[1].split('"\n')[0]
            return {"a_how": line if line in fine else "it is not so", "b_true": "yes" if line in fine else "no"}
        film.ask = ask
        return film, film.tell("chocolate", 25, film.sources), asked

    def test_every_line_of_the_story_is_checked(self):
        says = ["If you bite into a cocoa bean, you spit it out at once.", "So farmers dry the beans in the sun for seven days.", "The beans are blue inside.",
                "Then a machine grinds them into a paste.", "And that's how a bitter bean becomes chocolate."]
        again = "Workers roast them until they smell sweet and turn brown."
        film, script, asked = self.story(says, {says[0], says[1], says[3], says[4], again})
        self.assertEqual([l["say"] for l in script["lines"]], [says[0], "So how is chocolate made?", says[1], again, says[3], says[4]])  # The question comes in any case.
        self.assertIn("it is not so", next(a for a in asked if "Write that line again" in a))
        self.assertEqual((script["title"], script["caption"]), (says[0].rstrip("."), f"{says[0]} How is chocolate made?"))  # What was made up is not posted.
        report = film.report()
        self.assertTrue(film.sure and report.startswith(explain.CHECKED))
        self.assertIn(f"OK: {says[1]}\n    Cocoa, https://example.org: Farmers dry", report)
        self.assertIn(f"OK: {says[3]}\n    {explain.COMMON}: ", report)

    def test_the_story_is_made_of_steps_that_are_true(self):
        says = ["You bite into a cocoa bean, and it is bitter.", "Who would eat that?", "But farmers dry the beans in the sun for seven days.", "Now the beans go into bags and are shipped.",
                "So a bitter bean becomes your chocolate."]
        film, script, asked = self.story(says, {*says}, steps=("The beans dry in blue bags.",) * 4)
        self.assertEqual([l["say"] for l in script["lines"]], says)  # It asks already, so nothing is added.
        told = next(a for a in asked if a.startswith("You explain things so well"))
        self.assertIn("- it is not so\n", told)  # What was wrong goes into the story the right way.
        self.assertNotIn("blue", told.split("Now another one")[1])

    def test_a_story_has_a_whole_question_and_an_end(self):
        says = ["You bite into a cocoa bean, and it is bitter.", "Why?", "But farmers dry the beans in the sun for seven days.", "Then the beans go into bags and are shipped."]
        end = "So your chocolate began as something nobody would eat."
        film, script, asked = self.story(says, {*says, end}, again=end)
        self.assertEqual([l["say"] for l in script["lines"]], [says[0], "So how is chocolate made?", *says[2:], end])

    def test_it_is_a_story_without_sources_too(self):
        says = ["You bite into a cocoa bean, and it is bitter.", "Who would eat that?", "But farmers dry the beans in the sun.", "Now the beans go into bags.", "So a bitter bean becomes your chocolate."]
        film, _, _ = self.story(says, {*says})
        film.sources = film.whole = []
        with mock.patch.object(film, "research", lambda *args: ""), mock.patch.object(film, "write", side_effect=AssertionError("the old way")):
            self.assertEqual([l["say"] for l in shorts.Line.script(film, "chocolate", 25)["lines"]], says)

    def test_the_lines_of_a_story_are_told_apart(self):
        film = self.film()
        long = "The warm milk goes into a round copper kettle, where a farmer stirs it slowly for an hour. Then the curds sink to the bottom, and somebody cuts them with a wire harp."
        self.assertEqual(film.spoken_lines("**1. You open the cheese.**\n\nLine 2: Who made the holes?\n- You open the cheese.\n" + long, 9), ["You open the cheese.", "Who made the holes?", *shorts.split_script(long)])
        self.assertEqual(film.spoken_lines("\n".join(f"Word{n} thing{n} place{n}." for n in range(9)), 4)[-1], "Word8 thing8 place8.")  # The end is always told.

    def test_a_number_that_no_source_gives_is_not_told(self):
        film = self.film()
        film.question = "How hot is the sun?"
        film.ask = lambda *args: {"a_how": "It is hot.", "b_true": "yes"}
        self.assertEqual(film.holds("It gets 900 degrees hot."), (None, "No source gives this number. Say it without a number."))
        self.assertEqual(film.holds("It gets very hot.")[0]["where"], explain.COMMON)
        film.whole = [("Wind", "The wind pushes the big blades of the turbine around.")]
        self.assertEqual(film.holds("The wind pushes the blades.")[0]["where"], "Wind")
        film.ask = lambda *args: {"a_how": "The wind pushes the blades.", "b_true": "no"}
        self.assertEqual(film.holds("The blades push the wind."), (None, "The wind pushes the blades."))  # The same words, the wrong way round.

    def test_a_story_that_does_not_hold_up_is_not_told(self):
        with mock.patch.object(shorts.Line, "tell", lambda self, *args: "from the sources alone"):
            film, script, asked = self.story([f"The bean number {n} sings a new song." for n in "abcde"], set())
        self.assertEqual((script, film.question), ("from the sources alone", ""))

    def test_the_sources_that_have_to_do_with_a_line(self):
        film = self.film()
        film.whole = [("A", "The beans come from far away. " * 3 + "A float shuts off the water in the tank. The beans are also shipped in large bags.")]
        self.assertEqual(film.near("Then a float closes and the water stops.", 1), "A float shuts off the water in the tank.")
        self.assertEqual(film.near("People like water."), "")

    def test_the_words_on_the_first_picture_come_from_the_film(self):
        film = self.film()
        itself = ["WHY SHOULD NOBODY", "EAT A RAW BEAN?"]
        for made, shown in ((("never", "eat the bean!"), ["NEVER", "EAT THE BEAN"]), (("deadly", "bean"), itself), (("", "bean"), itself), (("bean " * 5, "bean"), itself)):
            film.ask = lambda *args, made=made: dict(zip(("a_top", "b_bottom"), made))
            self.assertEqual(film.covered("Why should nobody really eat a raw bean?", "It is bitter."), shown)
        self.assertIsNone(film.covered("Why should absolutely nobody in the whole wide world eat a raw bean?", "It is bitter."))

    def test_what_is_inside_is_cut_open_and_gets_its_name(self):
        film = self.film()
        cast = {"chestnut": {"alive": False, "looks": "chestnut"}}
        line = {"say": "Inside the pod are forty beans under the soil.", "show": "pod", "who": "narrator", "props": ["chestnut"]}
        shot = film.shot({**SHOT, "g_thing": "chestnut", "m_shout": ""}, line, cast, None)
        self.assertEqual([shot[k] for k in ("thing_does", "does", "label", "place")], [explain.CUT, "points", "pod", "under the ground"])
        self.assertEqual(film.shot({**SHOT, "g_thing": "chestnut", "m_shout": ""}, line, cast, None)["label"], "")  # Once is enough.

    def test_the_picture_does_not_contradict_the_line(self):
        film, cast, before = self.film(), {"house": {"alive": False, "looks": "house"}}, None
        for say, who, does in (("If you stand outside, the wind pushes you.", "you", "sits"), ("The power goes to your home.", "nobody", "sits"), ("Then the house floats up.", "nobody", "floats away")):
            before = film.shot({**SHOT, "d_who": "nobody", "g_thing": "house", "h_thing_does": "floats away", "m_shout": ""}, {"say": say, "who": "narrator", "props": ["house"]}, cast, before)
            self.assertEqual((before["who"], before["thing_does"]), (who, does), say)

    def test_a_film_about_a_fridge_shows_the_fridge(self):
        film = self.film((["\U0001f43b"], [], ["\U0001f388"], ["\U0001f525"], []))
        film.topic, ask = "how a fridge gets cold", film.ask
        says = ["You turn the knob, and it hums like a bear.", "How does it get cold?", "The gas gets squeezed like a balloon.", "So the farmer lets the heat out.", "So the cold is only heat that left."]
        lines = [{"say": s, "show": "bear" if not n else "", "who": "narrator"} for n, s in enumerate(says)]
        with mock.patch.object(web, "download", lambda address, kinds: b"<svg/>"):
            shots = film.direct(lines, film.props(lines))
        self.assertEqual([s["thing"] for s in shots], ["refrigerator"] * 5)
        self.assertEqual([s["also"] for s in shots], ["bear face", "", "balloon", "fire", "fire"])  # What it is compared with stands beside it.
        self.assertEqual([s["place"] for s in shots], ["kitchen"] * 3 + ["farm", "kitchen"])  # It stays there until a line goes somewhere else.
        self.assertEqual([s["who"] for s in shots], ["you", "you", "you", "farmer", "you"])  # Somebody else only if the line says so.
        self.assertEqual(explain.plain("It goes up, like a slide, and stops."), ("It goes up, and stops.", ", like a slide"))
        self.assertEqual(explain.plain("Cats like milk."), ("Cats like milk.", ""))

    def test_a_word_that_says_no_place_moves_nobody(self):
        for say, place in (("You stand outside, and the wind blows.", ""), ("How does it work?", ""), ("A motor drives the wheel.", "inside a machine"), ("You walk down the street.", "street")):
            self.assertEqual(cartoon.place_of(say, explain.HINTS), place, say)

    def test_nothing_is_shown_that_could_not_be_fetched(self):
        film = self.film(([], ["\U0001f968"], ["\U0001f36b"]))
        film.topic = "old things"
        lines = [{"say": s, "show": "", "who": "narrator"} for s in ("It is old.", "People like it.", "So chocolate is made every day.")]
        with mock.patch.object(web, "download", side_effect=web.WebError("no")):
            cast = film.props(lines)
        self.assertEqual((list(cast), film.drawn), (["chocolate bar"], {}))  # That one needs no picture.
        self.assertEqual([s["thing"] for s in film.direct(lines, cast)], ["", "", "chocolate bar"])  # No line says pretzel.

    def test_things_are_found_by_what_people_call_them(self):
        for text, thing in (("The wind pushes the blades.", "wind turbine"), ("cocoa beans", "beans"), ("Your car's tires", "automobile"), ("toilet paper", "roll of paper"),
                            ("copper wires", "electric plug"), ("It melts.", "")):
            self.assertEqual(explain.built(text), thing)

    def test_everything_that_can_be_chosen_is_on_the_stage(self):
        def code(name):
            return (explain.Path(explain.__file__).with_name("stage") / f"{name}.js").read_text(encoding="utf-8")
        for file, start, names in (("act", "const POSES =", explain.ACTS), ("act", "const DEEDS =", explain.MOVES), ("world", "const WORLD =", explain.PLACES),
                                   ("things", "const THINGS =", explain.BUILT)):
            text = code(file).split(start)[1]
            self.assertEqual([n for n in names if not re.search(rf"(?<![\w'])'?{re.escape(n)}'?\s*[(:]", text)], [], file)

    @skipUnless(shutil.which("node"), "needs Node to run the code of the stage")
    def test_the_backdrop_goes_from_the_holes_too(self):
        """A ring on loud green, with a green speck on it, and the same ring on white, where a hole might be a part of the thing."""
        code = (explain.Path(explain.__file__).with_name("stage") / "solid.js").read_text(encoding="utf-8")
        cut = code[code.index("function cutOut("):code.index("// A picture of anything, blown up")]
        ran = subprocess.run([shutil.which("node"), "-e", cut + """
            const look = back => { const N = 200, a = new Uint8ClampedArray(N * N * 4), g = {getImageData: () => ({data: a}), putImageData() {}};
              for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const r = Math.hypot(x - 100, y - 100), speck = Math.hypot(x - 100, y - 45) < 1.2; a.set([...(r > 30 && r < 70 && !speck ? [150, 60, 40] : back), 255], (y * N + x) * 4); }
              cutOut(g, N, 0, 0); return [[5, 5], [100, 100], [100, 50], [100, 45]].map(([x, y]) => a[(y * N + x) * 4 + 3] > 0); };
            console.log(JSON.stringify([look([40, 240, 20]), look([250, 250, 250])]));"""], capture_output=True, text=True, timeout=60)
        self.assertEqual(json.loads(ran.stdout or "0"), [[False, False, True, True], [False, True, True, True]], ran.stderr[-600:])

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
