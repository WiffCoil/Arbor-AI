import json
import tempfile
import threading
import unittest
from pathlib import Path

from spedicus.agent import stories, tools

PLAN = {name: about for name, about in stories.EXAMPLE.items()}
PLAN.update(who="Ada, a mail carrier", wants="to bring a letter to Mr. Holm", thing="an old key", ending="She opens the door with the key and he reads the letter.",
            start="Ada sorts letters. The old key hangs around her neck.", sees="The key fits the door of the house.", worse="The house is locked and it gets dark.")
PARTS = ["Ada wanted to bring the letter to Mr. Holm.\n\nThe old key hung around her neck.", "The bridge was closed, so she walked.", "She walked into the mud and lost her shoe.",
         "The house was locked. Then she saw that the key fits.", "She opened the door, and Mr. Holm read the letter."]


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
            self.assertLessEqual(set(shape["required"]), set(made))
            return made
        self.box.asker = ask
        return stories.Teller(self.box, ask)

    def writer(self, plan=PLAN, gaps=None):
        """A model that knows this story."""
        parts = list(PARTS)

        def answer(request, shape):
            asked = shape["properties"]
            if "a_who" in asked:
                return {field: plan[field[2:]] for field in asked}
            if "paragraphs" in asked:
                return {"paragraphs": parts.pop(0).split("\n\n")}
            if "a_wants" in asked:
                return {**dict.fromkeys(asked, PARTS[1]), "a_wants": "Ada wanted to bring the letter to Mr. Holm.", **(gaps or {})}
            if "numbers" in asked:
                return {"numbers": [2]}
            if "paragraph" in asked:
                return {"paragraph": "[2] The old key hung around her neck, because it was his."}
            return {"title": "The Old Key."}
        return self.teller(answer)


class StoryTests(Base):
    def test_a_story_is_planned_and_then_written_in_parts(self):
        title, story = self.writer().make("a mail carrier", 400)
        self.assertEqual((title, story), ("The Old Key", "\n\n".join(PARTS)))
        written = [r for r in self.asked if "Now write part" in r]
        self.assertEqual(len(written), len(stories.PARTS))
        self.assertIn(PARTS[1], written[2])  # Every part sees what is there already,
        self.assertIn("Stop before this happens: " + PLAN["but"], written[1])  # and what is still to come.
        self.assertIn("This is the end", written[4])

    def test_a_plan_with_a_hole_is_made_again(self):
        teller = self.writer()
        self.assertEqual(teller.holes(PLAN), "")
        self.assertIn("copies the example", teller.holes(stories.EXAMPLE))
        self.assertIn("key has to be seen at the beginning", teller.holes({**PLAN, "start": "Ada sorts letters."}))
        self.assertIn("Bruno comes out of nowhere", teller.holes({**PLAN, "worse": "It gets dark, and Bruno laughs."}))
        self.assertEqual(teller.holes({**PLAN, "worse": "It gets dark, and Bruno laughs."}, "People: Bruno, her dog"), "")

    def test_somebody_new_and_repetitions_are_noticed(self):
        teller = self.writer()
        self.assertIn("Bruno was never introduced", teller.slips("Then she saw Bruno at the door.", PARTS[0], PLAN))
        self.assertIn("was said already", teller.slips("Ada wanted to bring the letter to Mr. Holm.", PARTS[0], PLAN))
        self.assertEqual(teller.slips("On Monday she saw Ada.", PARTS[0], PLAN), "")
        self.assertEqual(teller.late("One came. Two came. Three came. Four came. And then came Bruno."), ["Bruno turns up near the end and was never introduced."])

    def test_what_is_not_told_is_put_right(self):
        teller = self.writer(gaps={"b_why": "NOT TOLD", "d_cause": "Because the moon fell into the sea."})  # The second is no sentence of the story.
        story = teller.make("a mail carrier", 400)[1]
        self.assertIn("because it was his", story)
        fixed = [r for r in self.asked if "Something is wrong with this story" in r]
        self.assertIn("why they need it", fixed[0])
        self.assertIn("why it goes wrong", fixed[1])

    def test_a_story_that_is_there_already_is_changed_only_where_it_must_be(self):
        text = "The Key\n\n" + "\n\n".join(PARTS)
        title, story, found = self.writer().mend(text, "she should be happier")
        self.assertEqual((title, found), ("The Key", ["she should be happier"]))
        self.assertTrue(story.startswith(PARTS[0].split("\n\n")[0]) and story.endswith(PARTS[-1]))
        self.assertEqual(self.writer().mend(text)[2], [])  # Nothing to do is an answer, too.
        self.assertEqual(stories.body("No title here.\nMore."), "No title here.\nMore.")

    def test_the_tool_shows_the_story_and_saves_it(self):
        self.writer()
        worked, text = self.box.run("write_story", {"idea": "a mail carrier"})
        self.assertTrue(worked, text)
        self.assertIn("do not repeat it", text)
        self.assertEqual(self.box.said, ["**The Old Key**\n\n" + "\n\n".join(PARTS)])
        saved = self.box.folder / "The Old Key.txt"
        self.assertTrue(saved.read_text(encoding="utf-8").startswith("The Old Key\n\nAda wanted"))

    def test_the_next_chapter_knows_the_first(self):
        first = self.writer()
        known = first.ask
        later = lambda request, shape: {"a_people": ["Ada, a mail carrier"], "b_happened": ["She found him.", "He read it."], "c_now": "In his house.", "d_open": "Who wrote it?"} \
            if "a_people" in shape["properties"] else known("", request, shape)
        teller = self.teller(later)
        teller.make("she goes home", 400, "\n\n".join(PARTS))
        self.assertTrue(any("Not settled yet: Who wrote it?" in r and "Now write part 1" in r for r in self.asked))

    def test_he_keeps_a_rule_only_if_it_helped(self):
        for good in (True, False):
            answers = iter(["B", "A"] if good else ["A", "A"])
            write = self.writer()
            inner, parts = write.ask, []

            def answer(request, shape):
                asked = shape["properties"]
                if "rule" in asked:
                    return {"rule": "Every try fails because of the try before it." if good else "Use big words."}
                if "c_better" in asked:
                    return {"a_flaw_of_a": "", "b_flaw_of_b": "", "c_better": "A" if (next(answers) == "B") else "B"}
                if "paragraphs" in asked:
                    parts.append(1)
                    return {"paragraphs": [f"Part {len(parts)} happened to Ada."]}
                return inner("", request, shape)
            self.teller(answer)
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
