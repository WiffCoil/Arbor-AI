import json
import re
import tempfile
import unittest
from pathlib import Path

from spedicus.agent import stories, tools

TOLD = ("Ada was a mail carrier, and she wanted to bring a letter to Mr. Holm, because it was forty years late. She wore an old key around her neck, which she had once found in the mail bag. "
        "But the bridge was closed, so she walked. Because she walked through the mud, she lost a shoe. When she came to the house at last, it was locked and it got dark. Then she saw that the "
        "key fits the door. So she opened it, and he read the letter.")
PARTS = ["Ada wanted to bring the letter to Mr. Holm.", "The old key hung around her neck.", "The bridge was closed, so she took off her cap and walked along the river.",
         "She stepped into the mud and it kept her shoe.", "The house was locked, and nobody answered.", "\"Is anybody there?\" she called.", "Then she looked down at the key.",
         "She opened the door, and Mr. Holm read the letter."]
STORY = "\n\n".join(PARTS)


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.box = tools.Toolbox(self.root / "work", self.root / "home", online=False)
        self.asked, self.roles = [], []

    def teller(self, answer):
        def ask(role, request, shape, **more):
            self.asked.append(request)
            self.roles.append(role)
            made = json.loads(json.dumps(answer(request, shape)))
            self.assertTrue(isinstance(made, str) if shape is None else set(shape["required"]) <= set(made))
            return made
        self.box.asker = ask
        return stories.Teller(self.box, ask)

    def writer(self, told=TOLD, gaps=None, text="# The Key\n\n" + STORY):
        """A model that knows this story."""
        def answer(request, shape):
            if not shape:
                return told if "tell a friend" in request else text
            asked = shape["properties"]
            if "a_wants" in asked:
                return {**dict.fromkeys(asked, PARTS[2]), "a_wants": PARTS[0], **(gaps or {})}
            if "numbers" in asked:
                return {"numbers": [2]}
            if "paragraph" in asked:
                return {"paragraph": "[2] The old key hung around her neck, because it was his."}
            return {"title": "The Old Key."}
        return self.teller(answer)


class StoryTests(Base):
    def test_a_short_story_is_told_to_a_friend_first_and_then_written_in_one_go(self):
        self.assertEqual(self.writer().make("a mail carrier with a key", 150), ("The Old Key", STORY))
        first, _, third, second = self.asked[:4]
        self.assertEqual(first, third)
        self.assertTrue(first.endswith("a mail carrier with a key"))  # What it is about comes last, or he forgets it.
        self.assertIn(TOLD, second)

    def test_a_long_one_is_written_in_parts(self):
        def answer(request, shape):
            part = re.search(r'part (.) of', request)[1]
            return f"This is what happened to Ada in part {part}, and so on. " + " ".join(f"In street {part}{n} Ada looked for the house, because of the letter." for n in range(30))
        teller = self.teller(answer)
        story = teller.write("a mail carrier", TOLD, 1300)
        written = self.asked
        self.assertEqual(len(written), 3)
        self.assertIn("happened to Ada in part 1", written[1])  # Every part sees what is there already,
        self.assertIn("Stop before this happens: But the bridge was closed", written[0])  # what is still to come,
        self.assertIn("This is the end", written[2])
        self.assertEqual(sum(sentence in w.split("Only this happens in it:")[1].split("\n")[0] for sentence in stories.shorts.split_script(TOLD) for w in written), 7)  # and its own piece.
        self.assertEqual(story.count("This is what happened"), 3)

    def test_what_is_said_twice_or_cut_off_is_left_out(self):
        self.assertEqual(stories.clean("**The House**\n\nShe ran to the old house. The door was\nThe radio was silent. {\"reasons\": 1}\n\n---\nShe ran to the old house. It was dark.", "The radio was silent."),
                         "She ran to the old house.\n\nThe radio was silent.\n\nIt was dark.")  # Four words may come back.
        self.assertEqual(stories.whole("She ran. The door was"), "She ran.")

    def test_going_round_in_circles_is_noticed_and_written_again(self):
        loop = "Elias held the needle against the lamp until it was warm. " + "He sat down. He dropped the needle. He opened the door. He closed the door. " * 5
        self.assertTrue(stories.circling(loop))
        self.assertTrue(stories.circling("He looked at the lamp. He took the cap. He saw a boat. He heard it creak. He went to bed. She called his name. He got up. She laughed. He laughed. They ate."))
        for fine in (STORY, stories.SCENE, stories.EXAMPLE[1]):
            self.assertFalse(stories.circling(fine))
        self.assertEqual(stories.clean(loop).count("He sat down."), 2)
        good = " ".join(f"On day {n} Ada waited at the bridge, because the letter was late." for n in range(12))
        tries = iter([loop * 3, good])
        self.assertEqual(self.teller(lambda request, shape: next(tries)).draft("Write.", 100, "", TOLD, ""), good)
        self.assertIn("round in circles", self.asked[1])
        tries = iter([loop * 3, "Ada ran, because it was late.", loop * 2])  # Never the longest circle.
        self.assertEqual(self.teller(lambda request, shape: next(tries)).draft("Write.", 100, "", TOLD, ""), "Ada ran, because it was late.")

    def test_the_next_chapter_does_not_begin_with_the_end_of_the_last_one(self):
        text = "Ada closed the door behind her and went home. " + " ".join(f"On day {n} Ada waited at the bridge, because the letter was late." for n in range(8))
        teller = self.teller(lambda request, shape: text)
        teller.past = "It rained. Ada closed the door behind her and went home."
        self.assertTrue(teller.draft("Write.", 80, "", TOLD, "People: Ada").startswith("On day 0"))

    def test_a_telling_with_a_hole_is_made_again(self):
        teller = self.writer()
        self.assertEqual(teller.astray(TOLD, "a mail carrier with an old key"), "")
        self.assertIn("copies the example", teller.astray(stories.EXAMPLE[1], "a baker in the snow"))
        self.assertIn("Nothing is said about: bottle", teller.astray(TOLD, "somebody who finds a bottle"))
        self.assertEqual(teller.astray(TOLD, "Chapter 2: a mail carrier walks to a locked house with her key and is surprised by thunder, wolves and pirates"), "")
        self.assertIn("Bruno comes out of nowhere", teller.astray(TOLD + " And then came Bruno.", "a mail carrier"))
        self.assertEqual(teller.astray(TOLD + " And then came Bruno.", "a mail carrier", "People: Bruno, her dog"), "")
        self.writer(told="Too short.").outline("a mail carrier", 300)
        self.assertIn("Tell all of it", self.asked[-1])

    def test_of_three_tellings_the_one_that_hangs_together_is_taken(self):
        loose = ("Ada was a mail carrier. It rained in Rome. Bakers like bread. A dog slept under the bridge. Nobody had milk. The moon was full of cheese. Then a trumpet played, and the circus came to town. Seven ships were painted green for a "
                 "parade. Some cook burned his thumb on Tuesday. Snow covered every roof in Norway. Children sang loudly. Grandpa bought eleven hats. An owl ate cake.")
        tries = iter([loose, TOLD, loose])
        self.assertEqual(self.teller(lambda request, shape: next(tries)).outline("a mail carrier", 300), TOLD)
        self.assertGreater(stories.soundness(stories.EXAMPLE[1]), 2 * stories.soundness(loose))
        self.assertEqual(stories.soundness("One. Two."), 0)

    def test_somebody_new_and_repetitions_are_noticed(self):
        teller = self.writer()
        self.assertIn("Bruno was never introduced", teller.slips("Then she saw Bruno at the door.", 5, STORY, TOLD))
        self.assertEqual(teller.slips("On Monday she saw Ada.", 5, STORY, TOLD), "")
        self.assertIn("too short", teller.slips("On Monday she saw Ada.", 100, STORY, TOLD))
        self.assertIn("only copies", teller.slips(TOLD, 60, "", TOLD))
        self.assertEqual(teller.late("One came. Two came. Three came. Four came. And then came Bruno."), ["Bruno turns up near the end and was never introduced."])

    def test_what_is_not_told_is_put_right(self):
        teller = self.writer(gaps={"b_why": "NOT TOLD", "d_cause": "Because the moon fell into the sea."})  # The second is no sentence of the story.
        story = teller.make("a mail carrier", 150)[1]
        self.assertIn("because it was his", story)
        fixed = [r for r in self.asked if "Something is wrong with this story" in r]
        self.assertIn("why they need it", fixed[0])
        self.assertIn("why it goes wrong", fixed[1])

    def test_a_story_that_is_there_already_is_changed_only_where_it_must_be(self):
        text = "The Key\n\n" + STORY
        title, story, found = self.writer().mend(text, "she should be happier")
        self.assertEqual((title, found), ("The Key", ["she should be happier"]))
        self.assertTrue(story.startswith(PARTS[0]) and story.endswith(PARTS[-1]))
        self.assertEqual(self.writer().mend(text)[2], [])  # Nothing to do is an answer, too.
        self.assertEqual(stories.body("No title here.\nMore."), "No title here.\nMore.")

    def test_the_tool_shows_the_story_and_saves_it(self):
        self.writer()
        worked, text = self.box.run("write_story", {"idea": "a mail carrier"})
        self.assertTrue(worked, text)
        self.assertIn("do not repeat it", text)
        self.assertEqual(self.box.said, ["**The Old Key**\n\n" + STORY])
        saved = self.box.folder / "The Old Key.txt"
        self.assertTrue(saved.read_text(encoding="utf-8").startswith("The Old Key\n\nAda wanted"))

    def test_the_next_chapter_knows_the_first(self):
        first = self.writer()
        known = first.ask
        later = lambda request, shape: known("", request, None) if not shape else {"a_people": ["Ada, a mail carrier"], "b_happened": ["She found him.", "He read it."], "c_now": "In his house.", "d_open": "Who wrote it?"} \
            if "a_people" in shape["properties"] else known("", request, shape)
        teller = self.teller(later)
        teller.make("she goes home with her letter", 150, STORY)
        self.assertTrue(any("Not settled yet: Who wrote it?" in r and "Now write the story of" in r for r in self.asked))

    def test_he_keeps_a_rule_only_if_it_helped(self):
        for good in (True, False):
            rule = "Every try fails because of the try before it." if good else "Use big words."
            self.teller(lambda request, shape: {"rule": rule} if shape else TOLD if (rule in self.roles[-1]) == good else "It rained. A cow ate. Bob ran. Tom sat. Mice hid. Kim fell. A bell rang.")
            text = stories.practise(self.box, self.box.asker, 1)
            self.assertIn("so it is kept" if good else "not kept", text)
        self.assertEqual(stories.learned(self.box.home), ["Every try fails because of the try before it."])
        self.assertIn("Every try fails because", stories.Teller(self.box, None).role())
        self.assertEqual(len({d["lesson"] for d in stories.craft(self.box.home)["done"]}), 2)  # Another lesson each time.

    def test_nothing_is_practised_in_a_private_chat(self):
        self.box.start_private()
        self.assertNotIn("practise_writing", [s["function"]["name"] for s in self.box.specs])
        self.assertIn("write_story", [s["function"]["name"] for s in self.box.specs])


if __name__ == "__main__":
    unittest.main()
