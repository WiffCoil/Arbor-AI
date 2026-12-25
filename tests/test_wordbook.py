import json
from unittest import mock

from spedicus.agent import explain, likeness, paint, web, wordbook
from tests.test_agent import Base

PAGES = json.dumps({"query": {"pages": {"1": {"index": 1, "title": "Compressor", "extract": "A machine that squeezes gas."}}}})


class WordbookTests(Base):
    def setUp(self):
        super().setUp()
        self.asked, self.looked, self.painted, self.kind, self.number = [], [], [], "part of a machine", 1
        self.box.online, self.box.tell, self.box.asker = True, lambda text: None, self.ask
        self.book = wordbook.Book(self.box)
        for thing, name, instead in ((web, "fetch", lambda url: (url, "", PAGES)), (likeness, "find", self.find), (paint, "paint", self.paint)):
            patch = mock.patch.object(thing, name, instead)
            patch.start()
            self.addCleanup(patch.stop)

    def ask(self, role, request, shape, **more):
        self.asked.append(request)
        if shape is wordbook.SAME:
            return {"a_number": self.number}
        if shape is wordbook.MEANING:
            return {"a_number": 1, "b_means": f"It is {len(self.asked)}."}
        if shape is likeness.WHAT:
            self.asked.pop()  # Counted with the meaning.
            return {"a_kind": "gas, liquid or powder" if '"hot gas"' in self.asked[-1] else self.kind}
        return {"b_search": "compressor of a fridge", "c_part_of": "a fridge"}

    def find(self, box, name, source="", draw=True, character=True, thing="", means="", within=""):
        self.looked.append((name, source))
        return b"SEEN", name, "https://wiki.test/compressor", "a black steel pot with two copper pipes"

    def paint(self, box, description, shape, like=None):
        self.painted.append((description, like))
        work = self.root / f"work{len(self.painted)}"
        work.mkdir()
        (work / "picture.png").write_bytes(b"MINE")
        return work / "picture.png", work, True

    def test_a_word_is_looked_up_once_and_kept(self):
        entry = self.book.learn("The compressor", "fridges")
        self.assertEqual((entry["word"], entry["thing"], entry["looks"]), ("compressor", True, "a black steel pot with two copper pipes"))
        self.assertIn("A machine that squeezes gas", self.asked[0])
        self.assertEqual(self.looked[0][0], "compressor of a fridge")
        self.assertEqual(entry["within"], "fridge")
        self.assertEqual(wordbook.Book(self.box).learn("compressor", "fridges")["means"], entry["means"])  # Also after a restart.
        self.assertEqual((len(self.asked), len(self.looked)), (2, 1))

    def test_he_draws_his_own_from_what_he_saw(self):
        file = self.book.drawing(self.book.learn("compressor", "fridges"))
        self.assertEqual(file.read_bytes(), b"MINE")
        self.assertIn("two copper pipes", self.painted[0][0])
        self.assertEqual(self.painted[0][1], b"SEEN")
        self.assertEqual(self.book.drawing(self.book.known("compressor")), file)
        self.assertEqual(len(self.painted), 1)

    def test_one_word_can_mean_two_things(self):
        self.book.learn("crane", "building houses")
        self.number = 0
        self.book.learn("crane", "birds")
        self.assertEqual([e["about"] for e in self.book.words()], [["building houses"], ["birds"]])
        self.number = 1
        self.assertEqual(self.book.learn("crane", "tall towers")["about"], ["building houses"])
        self.assertEqual(self.book.words()[-1]["about"], ["building houses", "tall towers"])
        self.assertEqual([self.book.drawing(e).name for e in self.book.words()], ["crane-2.png", "crane-1.png"])

    def test_what_cannot_be_seen_gets_no_picture(self):
        self.assertFalse(self.book.learn("hot gas", "fridges")["thing"])
        self.assertEqual(self.looked, [])

    def test_without_a_real_picture_nothing_is_drawn_and_it_is_looked_for_again(self):
        with mock.patch.object(wordbook.likeness, "find", side_effect=wordbook.likeness.LikenessError("none")):
            self.assertEqual(self.book.learn("compressor", "fridges")["seen"], "")
        self.assertTrue(self.book.learn("compressor", "fridges")["seen"])
        self.assertEqual((len(self.asked), len(self.looked), len(self.book.words())), (2, 1, 1))  # What it means was known.

    def test_offline_it_only_opens_the_book(self):
        self.book.learn("compressor", "fridges")
        self.box.online = False
        self.assertTrue(self.book.learn("compressor", "fridges"))
        self.assertIsNone(self.book.learn("theremin"))

    def test_a_picture_that_was_looked_up_before_is_not_looked_up_again(self):
        first = self.book.look("Levi", "Attack on Titan")
        self.assertEqual(self.book.look("Levi", "Attack on Titan")[0], first[0])
        self.assertEqual(len(self.looked), 1)

    def test_he_can_be_asked_to_learn_a_thing(self):
        worked, text = self.box.run("learn_thing", {"what": "compressor", "about": "fridges"})
        self.assertTrue(worked, text)
        self.assertIn("two copper pipes", text)

    def test_a_private_chat_leaves_nothing_in_the_book(self):
        self.box.start_private()
        wordbook.Book(self.box).learn("compressor")
        self.box.end_private()
        self.assertEqual(wordbook.Book(self.box).words(), [])

    def test_a_film_shows_what_was_looked_up_and_never_a_hot_dog(self):
        def ask(role, request, shape, **more):
            if shape is explain.PROPS:
                return {"lines": [["\U0001f32d"], ["\U0001f32d"], ["\U0001f9ca"]]}
            return {"b_home": "kitchen"} if shape is explain.LIVES else self.ask(role, request, shape)
        film = explain.Film(self.box, ask, None, self.root)
        film.drawn, film.topic, film.named, film.words = {}, "how a fridge gets cold", set(), self.book
        says = [("Your fridge hums.", "fridge"), ("The compressor squeezes the gas.", "compressor"), ("The hot gas goes to the back.", "hot gas")]
        lines = [{"say": say, "show": show} for say, show in says]
        cast = film.props(lines)
        self.assertEqual(list(cast), ["refrigerator", "compressor"])
        self.assertEqual(lines[1]["props"], ["compressor"])
        self.assertNotIn("hot dog", [name for line in lines for name in line["props"]])
        self.assertTrue(film.drawn["compressor"]["own"])
        self.assertEqual(film.home, "kitchen")
