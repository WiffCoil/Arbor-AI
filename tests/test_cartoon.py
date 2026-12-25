import json
import re
import unittest
import wave
from pathlib import Path
from unittest import mock

from spedicus.agent import addons, cartoon, shorts
from tests.test_agent import Base

STAGE = Path(cartoon.__file__).with_name("stage")
STORY = {"lines": [{"say": "You left the milk out.", "who": "narrator"}, {"say": "It grows a tiny lid.", "who": "narrator"},
                   {"say": "Now a worm looks at you.", "who": "narrator"}, {"say": "The worm screams, 'Where is my milk?'", "who": "worm"},
                   {"say": "You hide in the fridge.", "who": "narrator"}, {"say": "The fridge burps.", "who": "narrator"}]}
PLAN = {"a_first": "You left the milk out all night.", "b_trouble": "Milk", "c_wants": "to go home."}
SAID = ["It climbs on your bed.", "You put a lid on it.", "It drinks the lid.", "So you build a wall of bricks.", "It wears a hat and knocks.", "I am cold out here.",
        "You throw everything into the sea.", "Now the whole ocean is white.", "Fine. You open the fridge.", "It locks the door from inside.", "You eat your cereal dry."]


def tell():
    """A model that knows this story."""
    says = list(SAID)
    return lambda request, shape: PLAN if "a_first" in shape["properties"] else {"a_because": "", "b_say": says.pop(0)}


CAST = {"things": [{"alive": False, "looks": "white carton", "name": "milk carton"}, {"alive": False, "looks": "long and pink", "name": "Worm"},
                   {"alive": True, "looks": "a person", "name": "you"}]}
WORM = cartoon.APART["duck"]
SHOT = {"a_picture": "It happens.", "b_place": "kitchen", "c_night": True, "d_who": "you", "e_does": "stands", "f_feels": "scared", "g_thing": "worm",
        "h_thing_does": "grows", "i_thing_feels": "angry", "j_size": "big", "k_camera": "push in", "l_word": "worm", "m_shout": "NO WAY!"}


class CartoonTests(Base):
    def setUp(self):
        super().setUp()
        self.told, self.asked, self.roles = [], [], []
        self.box.tell = self.told.append

    def cartoon(self, answer, seen="worm", proofread=False):
        def ask(role, request, shape, **more):
            if "line_01" in shape["required"] and not proofread:
                return dict.fromkeys(shape["required"], "")  # Nothing to correct.
            self.asked.append(request)
            self.roles.append(role)
            made = json.loads(json.dumps(answer(request, shape)))
            self.assertLessEqual(set(shape["required"]), set(made))
            return made
        temp = self.root / "temp"
        temp.mkdir(exist_ok=True)
        film = cartoon.Cartoon(self.box, ask, lambda data, question, shape: {"a_parts": "", "b_name": seen, "b_choice": "none of them"}, temp)
        film.book, film.drawn = cartoon.Sketchbook(self.box.home), {}
        film.draw_sheets = lambda drawings: [b"picture"] * len(drawings)
        return film

    def test_what_is_wrong_with_a_line_is_said(self):
        for say, first, part in (("Milk is out.", True, "happen to"), ("Do you like milk?", True, "question"), ("This is pure chaos.", False, "filmed"),
                                 ("word " * 17, False, "17 words"), ("It pops!", False, "already")):
            self.assertIn(part, cartoon.line_fault(say, first, ["It pops"]))
        self.assertEqual(cartoon.line_fault("You left the milk out.", True), "")

    def test_every_line_follows_from_the_one_before(self):
        film = self.cartoon(tell())
        lines = film.story("milk", 40)
        self.assertEqual([l["say"] for l in lines], [PLAN["a_first"], *SAID])
        self.assertEqual([l["who"] for l in lines if l["who"] != "narrator"], ["milk"])
        self.assertIn(f'why this comes from line 3: "{SAID[1]}"', self.asked[3])
        self.assertIn("to go home", self.asked[1])
        self.assertEqual(cartoon.worn_out(["It drinks the glass.", "The milk fills your glass."], "milk"), ["glass"])
        self.assertEqual(len(self.cartoon(tell()).story("milk", 20)), len(lines) - 2)

    def test_a_line_that_is_not_good_is_written_again(self):
        plans = [{**PLAN, "a_first": "Milk can spoil."}, {**PLAN, "b_trouble": "The dog"}, PLAN]
        says = ["It feels like chaos.", "It rings the doorbell. All night.", "Milk is out.", "I drink my glass."]
        film = self.cartoon(lambda request, shape: plans.pop(0) if "a_first" in shape["properties"] else {"a_because": "", "b_say": says.pop(0) if says else "It hops."})
        lines = film.story("milk", 40)
        self.assertEqual(lines[0]["say"], PLAN["a_first"])
        self.assertIn("happen to", self.asked[1])
        self.assertIn("no The dog in the idea", self.asked[2])
        self.assertIn("filmed", self.asked[4])
        self.assertIn("taken from the example", self.asked[5])
        self.assertIn('not "I"', self.asked[7])
        self.assertEqual(lines[1]["say"], "Milk is out.")

    def test_copies_are_noticed(self):
        self.assertTrue(cartoon.copied("The milk sips. At three in the morning.", ["It sits on your face. At three in the morning."]))
        self.assertFalse(cartoon.copied("You put a lid on the carton.", ["You hide under the blanket."]))

    def test_whoever_speaks_gets_a_face(self):
        film = self.cartoon(lambda request, shape: CAST)
        lines = [dict(l) for l in STORY["lines"]]
        cast = film.cast(lines)
        self.assertEqual(list(cast), ["milk carton", "worm", "fridge"])  # The fridge is in the story and in the sketchbook.
        self.assertTrue(cast["worm"]["alive"])

    def test_parts_are_put_where_they_belong(self):
        shapes = {s["part"]: s for s in cartoon.build(cartoon.APART["duck"])}
        self.assertLess(shapes["head"]["x"], shapes["body"]["x"])
        self.assertLess(shapes["head"]["y"], shapes["body"]["y"])
        self.assertLess(shapes["beak"]["x"], shapes["head"]["x"])
        wheels = [s for s in cartoon.build(cartoon.APART["car"]) if s["part"] == "wheels"]
        self.assertEqual(wheels[0]["y"], wheels[1]["y"])
        self.assertEqual(wheels[0]["x"] + wheels[1]["x"], 400)
        for name, parts in cartoon.APART.items():
            self.assertEqual(cartoon.drawing_faults(cartoon.build(parts)), [], name)

    def test_only_a_drawing_that_is_recognized_is_kept(self):
        def draw(request, shape):
            fields = shape["properties"]
            return {"yes": False} if "yes" in fields else {"a_like": "snake", "b_change": "arms"} if "a_like" in fields else \
                {"a_part": "body", "a_surface": "furry", "b_parts": ["body: oval, red, small round", more]} if "b_parts" in fields else {"parts": WORM}
        more = "crest: triangle, red, small round, on head at top"
        film = self.cartoon(draw, seen="a duck")
        shapes, known = film.draw_thing("goblin", "small and green", True)
        self.assertFalse(known)
        self.assertEqual(len([a for a in self.asked if "thought it was: a duck" in a]), cartoon.TRIES - 1)
        self.assertIsNone(cartoon.Sketchbook(self.box.home).find("goblin"))
        better = cartoon.build(["body: oval, yellow, huge wide, furry", *WORM[1:], more])
        self.assertEqual(self.cartoon(draw, seen="goblins").draw_thing("goblin", "", True), (better, True))
        self.assertEqual(cartoon.Sketchbook(self.box.home).find("angry goblins"), better)

    def test_its_own_drawings_get_better_every_time(self):
        spots = iter(["a: oval, red, small round, on body at inside left", "b: oval, red, small round, on body at inside left",
                      "c: oval, red, small round, on body at inside bottom"])
        film = self.cartoon(lambda request, shape: {"a_part": "head", "a_surface": "plain", "b_parts": [
            "spot " + next(spots)]}, seen="goblin")
        film.book.keep("goblin", WORM)
        for more in (1, 1, 2):  # The second spot would hide the first.
            film.draw_thing("goblin", "", True)
            self.assertEqual(len(film.book.recipes["goblin"]), len(WORM) + more)
        self.assertEqual(film.draw_thing("cat", "", True), (film.book.given["cat"], True))

    def test_a_thing_is_found_by_part_of_its_name(self):
        book = cartoon.Sketchbook(self.box.home)
        self.assertEqual(book.find("milk"), book.given["milk carton"])
        self.assertIsNone(book.find("bagpipe"))
        lines = [{"say": "A worm looks at you.", "who": "narrator"}, {"say": "Milk!", "who": "giant"}]
        cast = self.cartoon(lambda request, shape: {"things": [{"name": "giant", "alive": True, "looks": ""}, {"name": "worm", "alive": False, "looks": ""}]}).cast(lines)
        self.assertEqual((list(cast), lines[1]["who"], cast["worm"]["alive"]), (["worm"], "worm", True))

    def test_a_drawing_gets_the_color_of_the_story(self):
        book = cartoon.Sketchbook("/nowhere")
        green = cartoon.tinted(book.find("milk puddle"), "green puddle, angry yellow eyes")
        self.assertEqual(green[0]["color"], cartoon.COLORS["green"])
        self.assertEqual(cartoon.tinted(book.find("cat"), "soft fur"), book.find("cat"))

    def test_what_was_just_seen_is_not_on_the_list(self):
        cast, before = {"cat": {"alive": True}}, {"thing": "cat", "does": "panics", "thing_does": "shakes", "camera": "shake", "place": "kitchen", "night": False, "sizes": {}}
        left = cartoon.open_to({"say": "You see the cat.", "who": "narrator"}, cast, before)
        self.assertNotIn("shakes", left["h_thing_does"])
        self.assertNotIn("shake", left["k_camera"])
        self.assertIn("sits", left["h_thing_does"])
        self.assertNotIn("panics", cartoon.open_to({"say": "The cat smiles.", "who": "narrator"}, cast, before)["e_does"])
        form = cartoon.shot_form(cast, left)  # What is clear already is not asked.
        self.assertFalse({"d_who", "e_does", "g_thing", "b_place"} & set(form["required"]))
        self.assertEqual(form["properties"]["h_thing_does"]["enum"], left["h_thing_does"])

    def test_what_the_line_says_may_come_twice(self):
        cast, before = {"cat": {"alive": True}}, {"thing": "cat", "does": "runs", "thing_does": "chases", "camera": "shake", "place": "street", "night": False, "sizes": {}}
        self.assertEqual(cartoon.open_to({"say": "So you run.", "who": "narrator"}, cast, before)["e_does"], ["runs"])
        left = cartoon.open_to({"say": "The cat chases you and jumps on a bus.", "who": "narrator"}, cast, before)
        self.assertEqual((left["h_thing_does"], left["e_does"], left["d_who"]), (["chases", "jumps"], ["runs"], ["you"]))

    def test_who_acts_and_with_what(self):
        cast = {"sock": {"alive": True}, "pillow": {"alive": False}, "cake": {"alive": False}}
        left = lambda say, who="narrator": cartoon.open_to({"say": say, "who": who}, cast, None, "sock")
        for say, does, thing in (("So you throw a pillow at the sock.", "throws", "pillow"), ("So you give it a cake.", "gives", "sock"), ("So you give mom the cake.", "gives", "cake"), ("You hide it under the cake.", "holds", "sock"),
                                 ("You tie them together and walk out.", "holds", "sock"), ("So you eat the cake.", "eats", "cake"), ("The sock hugs you.", "hugs", "sock")):
            self.assertEqual((left(say)["e_does"], left(say)["g_thing"], left(say)["h_thing_does"]), ([does], [thing], ["sits"]), say)
        self.assertEqual(cartoon.doing("You forgot to feed the sock."), "")  # What did not happen is not seen.
        self.assertFalse({"holds", "throws", "eats", "hugs"} & set(left("The sock laughs.")["e_does"]))  # Nobody holds what acts by itself.
        self.assertFalse({"swallows", "explodes", "splashes"} & set(left("So you look at the sock.")["h_thing_does"]))  # That would be another story.
        self.assertNotIn("swallows", left("I want a hug.", "sock")["h_thing_does"])
        self.assertEqual(cartoon.moves("The sock swallows the pillow and punches you in the face.", "sock"), ["swallows", "hits"])
        self.assertEqual(cartoon.moves("It cannot run.", "sock"), [])
        for say, move in (("The sock climbs on your head.", "climbs on"), ("It sits down in your chair.", "sits in your chair"), ("It knocks on your bedroom door.", "knocks at the door"),
                          ("The sock kicks the door open.", "opens the door"), ("It follows you home.", "follows"), ("It steals the cake.", "grabs"), ("It hides behind you.", "hides behind"),
                          ("It waves at you.", "waves"), ("It climbs out of the box.", "jumps"), ("It opens the box.", "")):
            self.assertEqual(cartoon.moving(say, "sock"), move, say)
        for say, act in (("So you push it out.", "pushes"), ("You pull the sock.", "pulls"), ("You lock the door.", "locks the door"), ("You knock.", "knocks"), ("You climb a tree.", "climbs"),
                         ("Your mom laughs.", "laughs"), ("You dig a hole.", "digs"), ("You call the police.", "calls"), ("So you sit down.", "sits down"), ("You hide it.", "holds")):
            self.assertEqual(cartoon.doing(say), act, say)
        self.assertEqual(left("Now the sock sleeps in your bed.")["e_does"], ["sleeps"])
        self.assertEqual(left("So you lie down.")["h_thing_does"], ["sits", "shakes", "talks"])
        self.assertLessEqual({*cartoon.DOING, *cartoon.ALONE, *cartoon.BUSY}, set(cartoon.ACTS))
        self.assertFalse({*cartoon.BUSY, "gives"} & set(left("The sock waves at you.")["e_does"]))  # The stage would leave out the waving.
        self.assertEqual(cartoon.open_to({"say": "So you give it a cake.", "who": "narrator"}, cast, None, "sock")["h_thing_does"], ["sits"])
        self.assertEqual(cartoon.person_of("Your mom screams."), "mom")
        self.assertEqual(cartoon.place_of("It is as big as a car."), "")

    def test_a_thing_keeps_its_size(self):
        film = self.cartoon(lambda request, shape: {**SHOT, "h_thing_does": "sits"})
        film.trouble = "worm"
        shots = film.direct([{"say": say, "who": "narrator"} for say in ("A tiny worm looks at you.", "The worm smiles.", "The worm grows.", "It wears a tiny hat.", "The worm is giant.")],
                            {"worm": {"alive": True}})
        self.assertEqual([shot["size"] for shot in shots], ["small", "small", "small", "big", "giant"])
        self.assertEqual([shot["shout"] for shot in shots], ["NO WAY!", "", "NO WAY!", "", "NO WAY!"])

    def test_the_thing_of_the_line_is_shown(self):
        cast = {"milk": {}, "shoe": {}, "milk puddle": {}, "tissue box": {}}
        self.assertEqual(cartoon.meant("Suddenly, the milk is a giant green puddle.", "milk", cast, "shoe"), "milk puddle")
        self.assertEqual(cartoon.meant("It chases you across the bedroom floor.", "milk", cast, "milk puddle"), "milk puddle")
        self.assertEqual(cartoon.meant("Then it licks your shoe.", "milk", cast, "milk"), "milk")
        self.assertEqual(cartoon.meant("The boxes explode. The milk laughs.", "milk", cast, "shoe"), "milk")
        self.assertEqual(cartoon.meant("The milk hides in the tissue box.", "shoe", cast, "shoe", "milk"), "milk")
        self.assertEqual(cartoon.meant("You run.", "", cast, "milk"), "")

    def test_a_story_stays_where_it_is(self):
        film = self.cartoon(lambda request, shape: SHOT)
        film.trouble, cast = "milk", {"milk": {"alive": True}, "worm": {"alive": True}}
        line = lambda say: {"say": say, "who": "narrator"}
        first = film.shot({**SHOT, "c_night": False}, line("You left the milk out."), cast, None)
        second = film.shot({**SHOT, "b_place": "space"}, line("It drinks the lid."), cast, first)
        self.assertEqual((second["place"], second["night"], second["thing"]), ("kitchen", False, "milk"))
        third = film.shot(SHOT, line("You hide in bed. At three in the morning."), cast, second)
        self.assertEqual((third["place"], third["night"]), ("bedroom", True))

    def test_a_hug_is_a_hug(self):
        self.assertEqual(cartoon.doing("Fine, here is a hug, you little monster."), "hugs")
        self.assertEqual(cartoon.doing("So you throw a pillow at it to stop the hug."), "throws")
        self.assertEqual(cartoon.doing("The sock grabs your hand."), "")
        self.assertEqual(cartoon.doing("Now you are the sock in the laundry basket."), "is stuck")
        self.assertEqual(cartoon.moving("The sock swallows the pillow and punches you.", "sock"), "swallows")
        cast = {"sock": {"alive": True}, "washing machine": {"alive": False}, "monster": {"alive": False}, "book": {"alive": False}}
        self.assertEqual(cartoon.meant("Fine, here is a hug, you little monster.", "monster", cast, "sock", "sock"), "sock")
        film = self.cartoon(lambda request, shape: {**SHOT, "g_thing": "sock"})
        film.trouble = "sock"
        says = ("You lost a sock in the washing machine.", "The sock uses the book as a ramp.", "Fine, here is a hug, you little monster.")
        shots = film.direct([{"say": say, "who": "narrator"} for say in says], cast)
        self.assertEqual([shot["place"] for shot in shots], ["laundry room"] * 3)
        self.assertEqual((shots[0]["also"], shots[2]["thing_does"]), ("", "sits"))
        self.assertEqual((shots[1]["also"], shots[2]["does"], shots[2]["thing"], shots[2]["also"]), ("book", "hugs", "sock", ""))

    def test_only_slips_are_corrected(self):
        made = {"line_01": "You lost one sock.", "line_02": "2. The sock unties them and runs back inside.", "line_03": "The sock goes on a long holiday to Spain."}
        film = self.cartoon(lambda request, shape: made, proofread=True)
        lines = [{"say": say, "who": "narrator"} for say in ("You lost one sock.", "The sock untying them and runs back inside.", "The sock eats your pillow.")]
        self.assertEqual([line["say"] for line in film.proofread(lines)], ["You lost one sock.", "The sock unties them and runs back inside.", "The sock eats your pillow."])

    def test_we_see_what_the_line_says(self):
        self.assertEqual(cartoon.moving("The milk grows into a mountain.", "milk"), "grows")
        self.assertEqual(cartoon.moving("It rolls out of the window.", "milk"), "runs")
        self.assertEqual(cartoon.moving("You run from the milk.", "milk"), "")
        self.assertLessEqual(set(cartoon.MOVING), set(cartoon.MOVES))
        film = self.cartoon(lambda request, shape: {**SHOT, "k_camera": "close on face", "h_thing_does": "melts"})
        film.trouble = "worm"
        says = ["You left the worm out all night.", "The worm looks at you.", "You look back.", "The worm grows.", "You wait."]
        shots = film.direct([{"say": say, "who": "narrator"} for say in says], {"worm": {"alive": True}})
        near = [n for n, shot in enumerate(shots) if shot["camera"] in cartoon.CLOSE]
        self.assertTrue(near and all(b - a > 2 for a, b in zip(near, near[1:])), near)  # Mostly the whole place is seen.
        self.assertEqual(shots[3]["thing_does"], "grows")
        film = self.cartoon(lambda request, shape: {**SHOT, "h_thing_does": "swallows"})
        film.trouble = "worm"
        self.assertEqual([shot["thing_does"] for shot in film.direct([{"say": say, "who": "narrator"} for say in ("The worm looks at you.", "The worm swallows your hat.")],
                                                                     {"worm": {"alive": True}})], ["sits", "swallows"])
        self.assertEqual([shot["night"] for shot in shots], [True, False, False, False, False])  # It is found in the morning.

    def test_what_it_puts_on_stays_on(self):
        film = self.cartoon(lambda request, shape: SHOT)
        film.trouble = "worm"
        lines = [{"say": say, "who": "narrator"} for say in ("The worm looks at you.", "The worm wears a fake mustache.", "It jumps.", "You put on a hat.")]
        self.assertEqual([shot["wears"] for shot in film.direct(lines, {"worm": {"alive": True}})], [[], ["mustache"], ["mustache"], ["mustache"]])
        play = (STAGE / "play.js").read_text(encoding="utf-8")
        for name in cartoon.WEARS:
            self.assertTrue(re.search(rf"[{{,\s]{name}\(", play), name)

    def test_faces_are_left_to_the_stage(self):
        parts = ["puddle: oval, green, huge wide", "left eye: oval, yellow, big round, on puddle at top left"]
        self.assertEqual([s["part"] for s in cartoon.build(parts)], ["puddle"])

    def test_details_that_spoil_a_drawing_are_left_out(self):
        film = self.cartoon(lambda request, shape: {"yes": False} if "yes" in shape["properties"] else
                            {"a_part": "body", "a_surface": "furry", "b_parts": []}, seen="a bush")
        self.assertEqual(film.detail("duck", "yellow", WORM, "duck"), WORM)

    def test_choices_that_cannot_be_drawn_are_put_right(self):
        film, cast = self.cartoon(None), {"worm": {"alive": True, "looks": ""}}
        shot = film.shot({**SHOT, "g_thing": "nothing", "d_who": "nobody", "e_does": "eats", "k_camera": "close on thing", "l_word": "the"},
                         {"say": "What a night.", "who": "narrator"}, cast, None)
        self.assertEqual((shot["who"], shot["does"], shot["camera"], shot["when"]), ("you", "stands", "zoom in", ""))
        shot = film.shot({**SHOT, "g_thing": "nothing"}, {"say": "Where is my milk?", "who": "worm"}, cast, shot)
        self.assertEqual((shot["thing"], shot["speaker"], shot["alive"]), ("worm", "thing", True))
        self.assertNotEqual(film.shot(SHOT, {"say": "Now a worm.", "who": "narrator"}, cast, shot)["camera"], shot["camera"])

    def test_a_whole_film(self):
        """Everything but the model, the voices and the drawing browser, which need large downloads."""
        says = list(SAID)

        def answer(request, shape):
            fields = set(shape["properties"])
            return (PLAN if "a_first" in fields else {"a_because": "", "b_say": says.pop(0) if says else ""} if "b_say" in fields else CAST if "things" in fields else {"parts": WORM} if "parts" in fields else SHOT if "a_picture" in fields
                    else {"title": "You left the milk out", "caption": "What did you forget?", "hashtags": ["milk", "funny", "cartoon"]})
        film = self.cartoon(answer)
        jobs = []

        def work(folder, worker, *args, **more):
            job = json.loads(Path(args[0]).read_text(encoding="utf-8"))
            jobs.append((worker, job))
            if worker == "voice":
                return json.dumps([{"lasts": 2.0, "pauses": []} for _ in job["lines"]])
        with mock.patch.object(addons, "work", work), mock.patch.object(film, "_addon", lambda name: self.root), \
                mock.patch.object(film, "_program", lambda: "ffmpeg"), mock.patch.object(film, "inspect", lambda video, length: length), \
                mock.patch.object(film, "_ffmpeg", lambda *args: (film.temp / "video.mp4").write_bytes(b"film")), \
                mock.patch.object(self.box, "facts", lambda: ["They like videos with cats.", "Their dog is called Bo."]):
            folder, script, length = film.make("you left the milk out", 40, "puck", "auto", "My channel")
        self.assertTrue((folder / "video.mp4").is_file())
        self.assertIn(cartoon.MADE_BY, (folder / "post.txt").read_text(encoding="utf-8"))
        self.assertIn("They like videos with cats.", self.roles[0])
        self.assertNotIn("Bo", self.roles[0])
        voice, noise, stage = (next(job for name, job in jobs if name == kind) for kind in ("voice", "sound", "stage"))
        self.assertEqual(voice["lines"][-1], cartoon.ENDING)
        self.assertEqual(voice["cast"][cartoon.SPEAKS + 1], list(cartoon.VOICES["thing"]))
        self.assertEqual(stage["shots"][-1]["end"], "My channel")
        self.assertEqual(len(stage["shots"]), len(stage["timeline"]))
        self.assertAlmostEqual(stage["timeline"][-1]["end"], length)
        self.assertEqual(set(stage["book"]), {"milk", "worm", "fridge", "bed", "door", "hat"})
        self.assertIn("pop", [cue[0] for cue in noise["cues"]])

    def test_every_choice_is_explained(self):
        """The model does not see the form, so what it may choose has to be in the words."""
        for text, choices in ((cartoon.DIRECT, (cartoon.PLACES, cartoon.PEOPLE, cartoon.ACTS, cartoon.FEELINGS, cartoon.MOVES, cartoon.CAMERAS, cartoon.SIZES)),
                              (cartoon.DRAW, (cartoon.KINDS, cartoon.COLORS, cartoon.SIZES_OF, cartoon.FORMS, cartoon.PAIRS, cartoon.TURNS, cartoon.SURFACES))):
            for choice in (c for part in choices for c in part):
                self.assertRegex(text, rf"\b{choice}\b")

    def test_the_stage_knows_everything_that_can_be_chosen(self):
        play = "".join((STAGE / name).read_text(encoding="utf-8") for name in ("rooms.js", "play.js"))
        self.assertIn("PLACES.car=", play)
        for name in {*cartoon.PLACES, *cartoon.FEELINGS} - {"car"}:
            self.assertRegex(play, rf"(?m)^\s*'?{name}'?[(:]|[,{{]\s*'?{name}'?:", name)
        self.assertLessEqual(set(cartoon.HINTS), set(cartoon.PLACES))
        self.assertLessEqual(set(cartoon.SOUNDS), set(cartoon.MOVES))
        self.assertLessEqual(set(cartoon.ACT_SOUNDS), set(cartoon.ACTS))
        quiet = {"stands", "sits", "push in", "holds", "still"}  # What needs no drawing of its own.
        for name in {*cartoon.ACTS, *cartoon.MOVES, *cartoon.CAMERAS} - quiet:
            self.assertIn(f"'{name}'" if " " in name or f"'{name}'" in play else f"{name}:", play, name)
        for name in (*cartoon.KINDS, *cartoon.SURFACES):
            self.assertRegex(play, rf"(?m)^  {name}\(X,Y", name)
        for shapes in cartoon.Sketchbook(self.box.home).given.values():
            self.assertTrue(all(re.fullmatch("#[0-9a-f]{6}", s["color"]) and s["kind"] in cartoon.KINDS for s in shapes))


if __name__ == "__main__":
    unittest.main()
