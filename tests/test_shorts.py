import json
import os
import pathlib
import re
import shutil
import unittest
import wave
from unittest import mock

from spedicus.agent import addons, art, shorts, sound, web
from spedicus.agent.loop import Agent
from tests.test_agent import Base, FakeModel, call
from tests.test_reading import UploadTests

SCRIPT = {"title": "Three hearts: why?", "caption": "Odd but true.", "hashtags": ["ocean", "sea life"], "lines": [
    {"say": "An octopus has three hearts.", "show": "octopus"},
    {"say": "It also has nine lives.", "show": "octopus"},
    {"say": "Two hearts stop when it swims.", "show": "octopus swimming"},
    {"say": "So it would rather crawl.", "show": "sea floor"}]}


def commons(*pages):
    return json.dumps({"query": {"pages": {str(n): {"index": n, "title": f"File:{title}.jpg", "imageinfo": [{
        "mime": mime, "width": width, "height": 900, "url": f"https://upload.example/{title}",
        "thumburl": f"https://upload.example/thumb/{title}", "descriptionurl": f"https://commons.example/{title}",
        "extmetadata": {"LicenseShortName": {"value": license}, "Artist": {"value": "<a href='x'>Ann &amp; Bo</a>"}}}]}
        for n, (title, license, mime, width) in enumerate(pages)}}})


class ShortTests(Base):
    def setUp(self):
        super().setUp()
        self.told, self.box.tell = [], None
        self.box.tell = self.told.append

    def line(self, *answers, yes=lambda data: True, fits=True):
        answers = list(answers)

        def ask(role, request, shape, **more):
            return {"fits": fits} if shape is shorts.FITS else json.loads(json.dumps(answers.pop(0)))
        temp = self.root / "temp"
        temp.mkdir(exist_ok=True)
        return shorts.Line(self.box, ask, lambda data, question, shape: {"yes": yes(data)}, temp)

    def test_the_users_words_are_never_changed(self):
        text = "Hello there. Is it 3.5 metres?  Yes!\nGo \u2014 now"
        self.assertEqual(shorts.split_script(text), ["Hello there.", "Is it 3.5 metres?", "Yes!", "Go \u2014 now"])

    def test_captions_follow_the_pauses(self):
        times = shorts.word_times("When it swims, two hearts stop.", 10, 3.0, [(0.2, 0.3), (1.4, 1.8)])
        self.assertEqual([w for w, _, _ in times], "When it swims, two hearts stop.".split())
        self.assertAlmostEqual(times[2][2], 11.4)
        self.assertAlmostEqual(times[3][1], 11.8)
        self.assertAlmostEqual(times[-1][2], 13.0)
        text = shorts.captions(["Big {\\b1}news today."], [{"lasts": 2.0, "pauses": []}])
        events = [l for l in text.splitlines() if l.startswith("Dialogue")]
        self.assertEqual(len(events), 3)
        self.assertNotIn("\\b1", text)
        self.assertRegex(events[0], r"0:00:00\.00,0:00:0\d\.\d\d,Words")

    def test_only_free_pictures_and_their_makers(self):
        reply = commons(("a", "CC BY-SA 4.0", "image/jpeg", 2000), ("b", "CC BY 4.0", "image/jpeg", 2000),
                        ("c", "Public domain", "image/png", 2000), ("d", "CC0", "image/tiff", 2000),
                        ("e", "CC BY-NC 2.0", "image/jpeg", 2000), ("f", "CC BY 2.0", "image/jpeg", 300))
        with mock.patch.object(web, "fetch", lambda url: (url, "application/json", reply)):
            found = shorts.find_pictures("octopus")
        self.assertEqual([f["address"][-1] for f in found], ["b", "c"])
        self.assertEqual(found[0]["credit"], "b.jpg, by Ann & Bo, CC BY 4.0, https://commons.example/b")

    def test_pictures_are_looked_at_and_gaps_are_filled(self):
        pages = {"octopus": [{"address": "map", "credit": "1"}, {"address": "good", "credit": "2"}],
                 "octopus swimming": [], "sea floor": [{"address": "floor", "credit": "3"}]}
        line = self.line({"lines": []}, yes=lambda data: data != b"map")
        with mock.patch.object(shorts, "find_pictures", pages.get), \
                mock.patch.object(web, "download", lambda address, kinds=(): address.encode()):
            got = line.pictures(SCRIPT["lines"], "", "photos")
        self.assertEqual([credit for _, credit in got], ["2", art.CREDIT, art.CREDIT, "3"])
        self.assertEqual(got[0][0].read_bytes(), b"good")

    def test_a_site_that_is_down_is_not_asked_for_ever(self):
        asked = []

        def down(words):
            asked.append(words)
            raise web.WebError("no")
        lines = [{"say": "x", "show": str(n)} for n in range(8)]
        line = self.line({"lines": []})
        with mock.patch.object(shorts, "find_pictures", down), mock.patch.object(web, "download", down):
            self.assertEqual(line.pictures(lines, "", "photos"), [({"place": "plain", "blue": False, "art": []}, "")] * 8)
        self.assertEqual(len(asked), 2)
        self.assertIn("it is animated", line.notes[0])
        self.assertIn("without pictures", line.notes[1])

    NOTES = ("From Octopus:\nOctopuses have three hearts. The systemic heart becomes inactive when the animal is swimming. "
             "Thus the octopus tires quickly and prefers to crawl.")

    GOOD = {"copied": "Octopuses have three hearts.", "extra": "nothing", "right": True}
    BAD = {"copied": "none", "extra": "all of it", "right": False}
    HALF = {"copied": "The systemic heart becomes inactive when the animal is swimming.", "extra": "why", "right": False}

    def test_a_line_needs_its_words_in_the_source(self):
        def ok(say, *answers):
            return self.line(*answers).confirm(say, self.NOTES)["ok"]
        self.assertTrue(ok("Octopuses have three hearts.", self.GOOD))
        # The model says yes, but quotes something that the source does not say.
        self.assertFalse(ok("x", {**self.GOOD, "copied": "Squid evolved nine separate brains long ago."}))
        # A made-up reason uses words that are not in the source, so the model has to find them there.
        claim = "Its heart stops when swimming to conserve energy."
        self.assertEqual(shorts.new_words(claim, self.NOTES, ""), ["stops", "conserve", "energy"])
        self.assertFalse(ok(claim, self.GOOD, {"stops": "inactive", "conserve": "none", "energy": "None."}))
        self.assertFalse(ok(claim, self.GOOD, {"stops": "inactive", "conserve": "saves", "energy": "power"}))
        self.assertTrue(ok("Its heart stops.", self.GOOD, {"stops": "becomes inactive"}))
        # Which ones and how many has to be in the sentence itself.
        inactive = "The systemic heart becomes inactive when the animal is swimming."
        self.assertEqual(shorts.new_words("All three hearts become inactive.", self.NOTES, inactive), ["all", "three"])
        self.assertEqual(shorts.new_words("Octopuses have three hearts.", self.NOTES, self.GOOD["copied"]), [])
        # Lines with numbers are also asked about by themselves, in case the right words are mixed up.
        self.assertFalse(self.line(self.GOOD, fits=False).confirm("Octopuses have three hearts.", self.NOTES)["ok"])
        self.assertTrue(self.line(self.GOOD, fits=False).confirm("The octopus prefers to crawl.", self.NOTES)["ok"])
        # So are lines whose source was not copied exactly. What counts is what the source really says.
        turned = {**self.GOOD, "copied": "The octopus becomes inactive when the animal is swimming."}
        self.assertFalse(self.line(turned, fits=False).confirm("The octopus prefers to crawl.", self.NOTES)["ok"])
        self.assertEqual(self.line(turned).confirm("The octopus prefers to crawl.", self.NOTES)["copied"],
                         "The systemic heart becomes inactive when the animal is swimming.")
        # A wrong number, and the opposite, are not taken for small words.
        self.assertEqual(shorts.new_words("An octopus has one heart.", self.NOTES, self.GOOD["copied"]), ["one"])
        self.assertIn("not", shorts.new_words("Octopuses can\u2019t have three hearts.", self.NOTES, self.GOOD["copied"]))
        denied = "Sharks do not sleep like people."
        line = self.line({**self.GOOD, "copied": denied}, fits=False)
        self.assertFalse(line.confirm("Sharks sleep like people.", denied)["ok"])
        self.assertFalse(ok("It never sleeps.", {**self.GOOD, "copied": "none"}, {"yes": False}))
        # An opinion needs no source. A claim without one is not an opinion.
        self.assertTrue(ok("Nature is odd.", {**self.GOOD, "copied": "none"}, {"yes": False}))
        self.assertFalse(ok("It has nine brains.", {**self.GOOD, "copied": "none"}, {"yes": True}))

    def test_doubtful_lines_are_rewritten_or_left_out(self):
        def fresh():
            script = json.loads(json.dumps(SCRIPT))
            script["lines"] = [{"say": s, "show": "octopus"} for s in ("Octopuses have three hearts.", "It has nine lives.",
                               "The octopus tires quickly.", "The octopus prefers to crawl.")]
            return {**script, "caption": "Octopuses crawl."}
        good, bad, half = self.GOOD, self.BAD, self.HALF
        better = {"say": "The systemic heart becomes inactive."}
        # The answers are for the four lines, the title and the caption.
        line = self.line(good, half, better, good, good, good, good, good)
        line.sources = [("Squid", "Squid have ten arms."), ("Octopus", self.NOTES)]
        self.assertEqual(line.check(fresh(), self.NOTES)["lines"][1]["say"], better["say"])
        self.assertEqual((line.notes, line.sure), ([], True))
        self.assertTrue(line.report().startswith(shorts.CONFIRMED))
        self.assertIn("    Octopus: Octopuses have three hearts.", line.report())
        # Still wrong after it was written again, and there is nothing to write a new caption from.
        line = self.line(good, half, better, bad, good, good, good, bad)
        script = line.check(fresh(), self.NOTES)
        self.assertEqual((len(script["lines"]), script["caption"], line.sure), (3, "Octopuses have three hearts. The octopus tires quickly.", True))
        self.assertIn("nine lives", line.notes[0])
        self.assertNotIn("nine lives", line.report())
        # What replaces it must not say the same as another line.
        line = self.line(good, half, {"say": "An octopus has three hearts."}, good, good, good, good)
        self.assertEqual(len(line.check(fresh(), self.NOTES)["lines"]), 3)
        # A title that does not hold up gives way to a line that does.
        line = self.line(good, bad, good, good, bad, bad, bad)
        script = line.check(fresh(), self.NOTES)
        self.assertEqual(script["title"], "Octopuses have three hearts")
        self.assertTrue(script["caption"].startswith("Octopuses have three hearts. "))
        # But its first part may hold up.
        line = self.line(good, bad, good, good, bad, good, good)
        self.assertEqual(line.check(fresh(), self.NOTES)["title"], "Three hearts")
        # Too little is left, or the user wrote the words: keep them and say so.
        for final, answers in ((False, [good, bad, bad, good, good, good]), (True, [good, half, good, good, good, good])):
            line = self.line(*answers)
            self.assertEqual(len(line.check(fresh(), self.NOTES, final)["lines"]), 4)
            self.assertFalse(line.sure)
            self.assertIn("NOT CONFIRMED: It has nine lives.", line.report())
        # Without sources nothing counts as confirmed.
        line = self.line(*[good] * 6)
        line.check(fresh(), "")
        self.assertTrue(line.report().startswith(shorts.UNCONFIRMED))

    def test_one_word_too_many_does_not_cost_a_line(self):
        asked, answers = [], [self.GOOD, {"tiny": "none"}, {"say": "Octopuses have three hearts."}] + [self.GOOD] * 5
        line = self.line()
        line.ask = lambda role, request, shape, **more: asked.append(request) or (
            {"fits": True} if shape is shorts.FITS else dict(answers.pop(0)))
        script = {"title": "Octopuses", "caption": "Octopuses crawl.", "lines": [
            {"say": say, "show": "x"} for say in ("Octopuses have three tiny hearts.", "The octopus tires.", "It crawls.")]}
        self.assertEqual(line.check(script, self.NOTES)["lines"][0]["say"], "Octopuses have three hearts.")
        self.assertIn("The source does not say: tiny.", asked[2])
        self.assertEqual((answers, line.notes, line.sure), ([], [], True))

    def test_a_script_that_does_not_hold_up_is_written_again(self):
        line, asked = self.line(), []

        def check(script, facts):
            line.sure, line.doubts = len(asked) > 1, ["It has nine lives."]
            line.notes.append(f"check {len(asked)}")
            return script
        line.research, line.check = lambda topic, seconds: "notes", check
        line.write = lambda *args: asked.append(args) or SCRIPT
        line.speak = lambda lines, voice: [{"lasts": 2, "pauses": []}] * 4
        line.pictures = lambda lines, place, look: [(None, "")] * 4
        line.edit, line.inspect, line.pack = lambda *args: None, lambda *args: 8, lambda *args: self.root
        line.tell = lambda topic, seconds, facts: None  # Not enough to choose from.
        line.make("octopus", 20, "", "", "heart")
        self.assertEqual(asked, [("octopus", 20, "notes"), ("octopus", 20, "notes", ["It has nine lives."])])
        self.assertEqual(line.notes, ["check 2"])

    HONEY = """From Honey, https://honey.example:
Honey is made by bees from the nectar of many flowers. Samples of old honey have proven edible after thousands of years.
Its high sugar and acid keep most germs from growing in it. This makes it useful on small wounds as well.
Honey production has beginnings in prehistoric times. Short one."""

    def teller(self, picks, says, holds=lambda say: True, odd=(), ties=()):
        """A line whose model picks these sentences and says these things. Returns it and what it was asked."""
        odd, ties = list(odd), dict(ties)
        line, asked = self.line(), []

        def ask(role, request, shape, **more):
            asked.append(request)
            if shape is shorts.PICKS:
                return picks.pop(0)
            if shape is shorts.ASKS:
                return {"question": "Why does honey never spoil?"}
            if shape is shorts.ORDER:
                self.ordering = request
                return {"a_steps": "", "b_order": list(getattr(self, "order", []))}
            if shape is shorts.ODD:
                return {"odd": odd.pop(0) if odd else []}
            if shape is shorts.LINE:
                say = re.search("Then it says: (.*)", request)[1]
                return {"say": ties.get(say, say)}
            if shape is shorts.WRAP:
                return {"title": "Old honey", "post": "Honey keeps.", "hashtags": ["honey"]}
            fact = re.search("tells this fact: (.*)", request)[1]
            return {"say": says[fact[:9]].pop(0), "show": "honey"}
        line.ask, line.sources = ask, [("Honey, https://honey.example", self.HONEY.split("\n", 1)[1])]
        line.confirm = lambda say, facts: {"ok": holds(say), "copied": facts, "where": "", "added": []}
        return line, asked

    def test_true_sentences_are_chosen_first_and_then_told(self):
        line, asked = self.teller(
            [{"a_first": 2, "b_what": 3, "c_steps": [3, 2, 99, 5, 1], "d_last": 4}],
            {"Samples o": ["Honey can be eaten after thousands of years."], "Its high ": ["Sugar and acid keep the germs away."],
             "This make": ["Honey cures everything.", "People put it on small wounds too."], "Honey pro": ["Humans make honey."] * 2,
             "Honey is ": ["Bees make it from flower nectar."]}, lambda say: say not in ("Honey cures everything.", "Humans make honey."))
        script = line.tell("why honey never spoils", 14, self.HONEY)
        self.assertEqual([l["say"] for l in script["lines"]], [
            "Honey can be eaten after thousands of years.", "Sugar and acid keep the germs away.", "Bees make it from flower nectar.",
            "People put it on small wounds too."])
        self.assertNotIn("Short one", asked[0])  # Too little to tell.
        wound = next(a for a in asked if "tells this fact: This makes" in a)
        self.assertIn("It follows on from: Its high sugar", wound)  # "This" means nothing without the sentence before.
        self.assertIn("This was wrong, so say it differently: Honey cures everything.", asked[asked.index(wound) + 1])
        self.assertEqual((script["title"], script["caption"], line.sure, line.notes), ("Old honey", "Honey keeps.", True, []))
        report = line.report()
        self.assertTrue(report.startswith(shorts.CONFIRMED))
        self.assertIn("OK: Bees make it from flower nectar.\n    Honey, https://honey.example: Honey is made by bees", report)
        self.assertNotIn("Humans", report)

    def test_steps_are_told_in_the_order_in_which_they_happen(self):
        line, _ = self.teller([], {})
        lines = [{"say": s} for s in ("It is eaten.", "It is baked.", "It is mixed.")]
        self.order = [3, 2, 1]
        self.assertEqual([l["say"] for l in line.ordered("How?", lines)], ["It is mixed.", "It is baked.", "It is eaten."])
        self.assertIn("2. It is baked.", self.ordering)
        self.order = [3, 3, 1]  # Not an order.
        self.assertEqual(line.ordered("How?", lines), lines)

    def test_the_lines_answer_one_question_and_follow_on(self):
        says = {"Samples o": ["Honey can be eaten after thousands of years."], "Its high ": ["Sugar and acid keep the germs away."],
                "This make": ["People put it on small wounds too."], "Honey pro": ["Humans made honey long ago."], "Honey is ": ["Bees make it from flower nectar."]}
        line, asked = self.teller([{"a_first": 2, "b_what": 1, "c_steps": [5, 3], "d_last": 4}], says, odd=[[3]], ties={
            "Bees make it from flower nectar.": "And bees make it from flower nectar.",
            "Sugar and acid keep the germs away.": "Because sugar and acid keep the germs away.",  # A reason nobody gave.
            "People put it on small wounds too.": "Then people put it on wounds."})
        self.assertEqual([l["say"] for l in line.tell("honey", 14, self.HONEY)["lines"]], [
            "Honey can be eaten after thousands of years.", "And bees make it from flower nectar.",
            "Sugar and acid keep the germs away.", "Then people put it on wounds."])
        self.assertTrue(all("Why does honey never spoil?" in a for a in asked if "a_first" in a))
        self.assertTrue(shorts.PAPERWORK.search("The DGA made pages 64 to 71 of the guide."))
        self.assertFalse(shorts.PAPERWORK.search("The rocket burned 20 tons of fuel in a second."))

    def test_it_says_when_there_is_not_enough_to_tell(self):
        says = {"Samples o": ["Honey can be eaten after thousands of years."], "Its high ": ["Sugar and acid keep the germs away."],
                "Honey is ": ["Bees make it from flower nectar."], "This make": ["Honey cures."] * 2, "Honey pro": ["Humans make honey."] * 2}
        line, _ = self.teller([{"a_first": 2, "b_what": 3, "c_steps": [3, 4, 5], "d_last": 1}], json.loads(json.dumps(says)),
                              lambda say: say not in ("Honey cures.", "Humans make honey."))
        self.assertEqual(len(line.tell("honey", 45, self.HONEY)["lines"]), 3)
        self.assertIn("shorter than the 45 seconds", line.notes[0])
        line, _ = self.teller([{"a_first": 2, "b_what": 3, "c_steps": [3, 4, 5], "d_last": 1}], says, lambda say: say.startswith("Honey can"))
        says.update({key: ["Wrong."] * 2 for key in says if key != "Samples o"})
        self.assertIsNone(line.tell("honey", 45, self.HONEY))

    def test_the_page_is_opened_when_searching_is_refused(self):
        self.box.online = True
        text = ("This article needs more citations. Please help improve this article by adding citations to reliable sources.\n"
                "The hiccup is a sudden twitch of the diaphragm[1][note 2] that closes the vocal cords after 35 milliseconds.[a]")
        for title, found in (("Hiccup - Wikipedia", 1), ("Something else", 0)):
            opened = []
            with mock.patch.object(web, "search", side_effect=web.WebError("Busy.")), \
                    mock.patch.object(web, "read", lambda a: opened.append(a) or (a, title, text if found else "Nothing of the kind. " * 9)):
                line = self.line({"search": "why hiccups", "thing": "hiccup reflex"})
                notes = line.research("Why we get hiccup reflex", 45)
            self.assertEqual((opened, len(line.sources)), ([web.ARTICLE + "hiccup_reflex"], found))
        self.assertEqual(notes, "")
        self.assertEqual(shorts.FOOTNOTE.sub("", "a[1]b[note 2]c[a]d[sic]"), "abcd[sic]")

    def test_scenes_show_what_is_said(self):
        self.assertEqual([art.by_name(w) for w in ("octopus swimming", "blood drops", "the rocket", "qwerty")],
                         ["\U0001f419", "\U0001fa78", "\U0001f680", ""])
        asked = []

        def download(address, kinds):
            asked.append(address)
            if "1f680" in address and address.endswith(".webp"):
                raise web.WebError("This page does not exist.")
            return b"" if "1f680" in address and address.endswith(".json") else b"picture"
        plan = {"lines": [{"motion": "pop", "place": "city", "things": ["\U0001fac0\U0001fac0", "\U0001fac0"]},
                          {"motion": "zoom", "place": "body", "things": ["a rocket \U0001f680"]},
                          {"motion": "shake", "place": "plain", "things": ["an octopus", "\U0001fac0"]}]}
        self.box.online = True
        line = self.line(plan)
        with mock.patch.object(web, "download", download):
            got = line.pictures(SCRIPT["lines"], "")
        shown = [(scene["place"], [(pathlib.Path(a["file"]).name, a["motion"], a["stops"]) for a in scene["art"]]) for scene, _ in got]
        self.assertEqual(shown[0], ("body", [("1fac0.json", "beat", False)] * 3))
        self.assertEqual(shown[1], ("space", [("1f680.svg", "zoom", False)]))
        self.assertEqual(shown[2], ("body", [("1fac0.json", "beat", True)] * 2))  # "Two hearts stop when it swims."
        self.assertEqual(shown[3][0], "plain")  # Nothing was planned for this line, so its words decide.
        self.assertIn("Google", got[0][1])
        self.assertEqual(len(asked), len(set(asked)))
        before, self.box.online = len(asked), False  # The artwork is kept.
        with mock.patch.object(web, "download", download):
            self.assertEqual(self.line(plan).pictures(SCRIPT["lines"], "")[0][0]["art"], got[0][0]["art"])
        self.assertEqual(len(asked), before)
        # A few come out wrong as shapes, and what was fetched before is better than nothing.
        folder, self.box.online = self.box.home / "art", True
        with mock.patch.object(web, "download", download):
            self.assertEqual(art.fetch(folder, "\U0001faa4").name, "1faa4.webp")
        (folder / "1f41d.webp").write_bytes(b"old")
        with mock.patch.object(web, "download", side_effect=web.WebError("Down.")):
            self.assertEqual(art.fetch(folder, "\U0001f41d").name, "1f41d.webp")
            self.assertIsNone(art.fetch(folder, "\U0001f42c"))

    def test_the_animal_of_the_topic_is_the_one_shown(self):
        flamingo, bird, crab, gear = "\U0001f9a9", "\U0001f426", "\U0001f980", "\u2699"
        animals = art.subjects("Why flamingos are pink")
        self.assertEqual((animals, art.subjects("octopus"), art.subjects("tea in space")), ([flamingo], ["\U0001f419"], []))
        for say, things, shown in (("Flamingos eat algae.", [bird, crab], [flamingo, crab]), ("They eat crabs.", [crab], [crab]),
                                   ("Enzymes help.", [gear], [gear]), ("Flamingos rest.", [gear], [flamingo, gear])):
            self.assertEqual(art.cast(things, say, animals), shown)
        self.assertEqual(art.cast([bird], "A bird.", []), [bird])

    def test_numbers_and_colors_fit_the_words(self):
        heart, octopus, blood = "\U0001fac0", "\U0001f419", "\U0001fa78"
        self.assertEqual(art.counted([octopus, heart], "Octopuses have three hearts."), [octopus, heart, heart, heart])
        self.assertEqual(art.counted([heart] * 3, "Two octopuses met."), [heart] * 3)
        (self.box.home / "art").mkdir(parents=True)
        for file in ("1fac0", "1f419", "1fa78"):
            (self.box.home / "art" / f"{file}.webp").write_bytes(b"x")

        def scenes(*lines):
            plan = {"lines": [{"motion": "pop", "place": "body", "things": [blood]}] * len(lines)}
            return art.plan(lambda *a, **k: plan, [{"say": l, "show": "x"} for l in lines], self.box.home / "art", False)
        got = scenes("Their blood is thick.", "Copper gives the blood a blue color.", "Our blood is red.")
        self.assertEqual([(s["blue"], s["art"][0]["blue"]) for s in got], [(True, True)] * 2 + [(False, False)])
        self.assertFalse(scenes("The heart pumps blood.", "Whales are blue.")[0]["blue"])

    def test_things_come_and_stop_when_they_are_mentioned(self):
        def heart(stops):
            return {"name": "anatomical heart", "stops": stops}
        scene = {"art": [{"name": "octopus", "stops": False}, heart(False), heart(True)]}
        spoken = [("Octopuses'", 0, 1), ("three", 1, 1.5), ("hearts", 1.5, 2), ("beat,", 2, 3), ("one", 3, 4), ("stops.", 4, 5)]
        art.in_step(scene, spoken)
        self.assertEqual([round(a["from"], 2) for a in scene["art"]], [-0.4, 1.65, 1.8])
        self.assertEqual([a.get("stop") for a in scene["art"]], [None, None, 4])
        alone = {"art": [heart(True)]}  # It beats once before it stops.
        art.in_step(alone, [("The", 0, 0.1), ("heart", 0.1, 0.3), ("stops", 0.3, 0.6), ("when", 0.6, 1), ("swimming.", 1, 2)])
        self.assertEqual(alone["art"][0]["stop"], 0.9)
        late = {"art": [heart(True), {"name": "volcano", "stops": False}, {"name": "rocket", "stops": False}]}
        art.in_step(late, [("It", 0, 0.5), ("rests:", 0.5, 1), ("volcano", 1, 1.2)])
        self.assertEqual([round(a["from"], 2) for a in late["art"]], [-0.4, 0.3, 0.3])
        self.assertEqual(late["art"][0]["stop"], 0.6)

    def test_pages_have_to_be_about_the_topic(self):
        pages = [("Pink Flamingos", "a", "A film."), ("Flamingo", "b", "A bird."), ("FP-5 Flamingo", "c", "A missile.")]
        self.assertEqual(self.line({"about": [2, 9, 2]}).fitting("why flamingos are pink", pages), [pages[1]])
        self.assertEqual(self.line({"about": []}).fitting("why flamingos are pink", pages), [])
        texts = {"a": "John Waters made it.", "b": "The bird is pink because of what it eats.", "c": "It flies."}
        self.box.online, asked = True, []
        find, about = {"search": "flamingo color science", "thing": "flamingos"}, {"about": [1, 2, 3, 4]}

        def search(query):
            asked.append(query)
            if "science" in query:
                raise web.WebError("Busy.")
            return "", pages
        with mock.patch.object(web, "search", search), \
                mock.patch.object(web, "read", lambda a: (a, {"b": "Flamingo"}.get(a, "Other"), texts.get(a, "Nothing here."))):
            line = self.line(find, about)
            line.research("why flamingos are pink")
        self.assertEqual((asked, [n for n, _ in line.sources]), (["flamingos", find["search"]], ["Flamingo, b"]))

    def test_copied_and_repeated_lines_are_not_said(self):
        source = "Octopuses have three hearts."
        lines = [{"fact": source, "say": s, "show": "octopus"} for s in
                 (source, "An octopus has three hearts.", "It would rather crawl.", "word " * 18, "?")]
        line = self.line({"title": "T", "post": "P", "hashtags": [], "lines": lines}, {"say": "It has  three."}, {"say": "Short."})
        self.assertEqual([l["say"] for l in line.write("octopus", 20, self.NOTES)["lines"]],
                         ["It has three.", "It would rather crawl.", "Short."])

    def test_sounds_come_when_things_happen(self):
        def thing(motion, comes, **more):
            return {"motion": motion, "from": comes, **more}
        scenes = [{"place": "ocean", "art": [thing("swim", 0), thing("swim", 1), thing("beat", 0.5), thing("beat", 1, stop=1.9)]},
                  {"place": "ocean", "art": []}, None, {"place": "fire", "art": [thing("fall", 0.2)]}]
        got, places = sound.cues(scenes, [0, 3, 5, 6], 8)
        kinds = [kind for kind, *_ in got]
        # One splash, a pop for each heart, and one heart that beats until the scene ends.
        self.assertEqual([kinds.count(k) for k in ("swim", "pop", "beat", "stop", "cut", "fall")], [1, 2, 3, 1, 2, 1])
        self.assertEqual([c[1] for c in got if c[0] in ("stop", "cut", "fall")], [1.9, 5, 6, 6.2])
        self.assertAlmostEqual(got[3][1] - got[2][1], 1 / 1.15)
        self.assertEqual(places, [["ocean", 0, 5], ["plain", 5, 6], ["fire", 6, 8]])
        self.assertEqual([sound.mood(s) for s in (scenes, [None], [scenes[3]])], ["calm", "curious", "tense"])
        self.assertEqual({p for fits in sound.MUSIC.values() for p in fits.split()}, set(art.PLACES))

    def test_the_voice_is_enough_if_there_is_no_music(self):
        line = self.line()
        line.music = "none"
        self.assertFalse(line.mix([], [], []))
        line.music, line._addon = "auto", mock.Mock(side_effect=addons.AddonError("Broken."))
        self.assertFalse(line.mix([{"lasts": 1}], [None], [30]))
        self.assertEqual(line.notes, ["It has no music, only the voice. Broken."])
        self.assertIn("no music called zork", self.bad("make_short", topic="tea", script="Hi there.", music="zork"))

    def test_own_pictures_are_matched_to_the_lines(self):
        for name in ("a.jpg", "b.png", "notes.txt"):
            (self.box.folder / name).write_bytes(name.encode())
        self.box.looker = lambda data, question: f"shows {data.decode()}"
        line = self.line({"pictures": [2, 1, 7]})
        got = line.pictures(SCRIPT["lines"], ".")
        self.assertEqual([f.name for f, _ in got], ["b.png", "a.jpg", "a.jpg", "b.png"])
        (self.box.folder / "empty").mkdir()
        with self.assertRaisesRegex(shorts.ShortError, "no pictures"):
            line.pictures(SCRIPT["lines"], "empty")

    def test_the_real_thing(self):
        """Installs the voice and the editor, so it needs the internet, and makes a video."""
        self.box.online = True
        self.box.library.add("Tea", "Tea is old. People drink it hot, or cold.")
        answers = {id(shorts.CLAIM): {**self.GOOD, "copied": "Tea is old. People drink it hot, or cold."},
                   id(shorts.SHOTS): {"title": "Tea: a test/try", "caption": "Cap.", "hashtags": ["tea time"], "show": ["tea"]},
                   id(art.PLAN): {"lines": [{"motion": "zoom", "place": "nature", "things": ["\u2615"]},
                                            {"motion": "shake", "place": "city", "things": ["\U0001f419", "\u2615", "\u2615"]}]}}
        self.box.asker, self.box.judge = lambda role, request, shape, notes="", steady=True: answers.get(
            id(shape)) or dict.fromkeys(shape["required"], "tea"), None
        with mock.patch.object(web, "search", side_effect=web.WebError("no")), mock.patch.object(web, "read", side_effect=web.WebError("no")):
            text = self.ok("make_short", topic="tea", script="Tea is old. People drink it hot, or cold.", look="icons")
        folder = self.box.folder / "Shorts" / "Tea a testtry"
        self.assertGreater((folder / "video.mp4").stat().st_size, 50_000)
        self.assertEqual(self.box.made, [folder / "video.mp4"])
        self.assertIn("#teatime", (folder / "post.txt").read_text(encoding="utf-8"))
        self.assertEqual((folder / "script.txt").read_text(encoding="utf-8"),
                         "Tea is old.\nPeople drink it hot, or cold.\n")
        self.assertNotIn("Tell the user", text)
        self.assertIn("Google", (folder / "post.txt").read_text(encoding="utf-8"))
        self.assertTrue((folder / "facts.txt").read_text(encoding="utf-8").startswith(shorts.CONFIRMED))
        self.assertTrue(re.search(r"Made a [3-8] second video", text), text)
        self.assertIn("no voice called zork", self.bad("make_short", topic="tea", script="Hi there.", voice="zork"))
        self.assertNotIn("no music", text)
        line = self.line()
        # Every kind of sound, in one go: five seconds of the user's own music, repeated, and then our own.
        shutil.copy(folder / "video.mp4", self.box.folder / "song.mp4")
        line._ffmpeg("-f", "lavfi", "-i", "sine=300:r=24000:d=5", "-ac", 1, "0.wav")
        moves = [{"motion": m, "from": 0.05} for m in ("swim", "fall", "zoom", "shake", "spin", "beat")]
        scenes = [{"place": p, "art": moves[n % 4:n % 4 + 3]} for n, p in enumerate(art.PLACES)]
        for line.music in ("song.mp4", *sound.MUSIC):
            self.assertTrue(line.mix([{}], scenes, [15] * len(scenes)), line.notes)
            with wave.open(str(line.temp / "mix.wav")) as mix:
                self.assertEqual((mix.getnchannels(), round(mix.getnframes() / mix.getframerate(), 1)), (2, 5.5))
        silent = line.temp / "video.mp4"
        line._ffmpeg("-f", "lavfi", "-i", "color=black:s=1080x1920:r=30:d=1", "-f", "lavfi", "-t", 1, "-i",
                     "anullsrc", "-c:v", "libx264", silent.name)
        with self.assertRaisesRegex(shorts.ShortError, "4.0; the voice cannot be heard; part of it is black"):
            line.inspect(silent, 4)


class ShowTests(UploadTests):
    test_upload = None

    def fetch(self, path, **headers):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=20)
        conn.request("GET", path, headers=headers)
        reply = conn.getresponse()
        return reply.status, reply.read(), dict(reply.getheaders())

    def test_only_finished_videos_can_be_fetched(self):
        video = self.box.folder / "video.mp4"
        video.write_bytes(b"0123456789")
        (self.box.folder / "secret.txt").write_text("secret")
        self.box.make_short = lambda topic: self.box.made.append(video) or "Made it"
        self.agent.llm = FakeModel([call("make_short", topic="x")], [{"content": "I made video.mp4."}])
        events = list(self.agent.ask("make one"))
        self.assertEqual([e["type"] for e in events], ["tool", "progress", "result", "file", "text", "done"])
        address = "/file?path=" + web.quote_plus(str(video))
        self.assertEqual(self.fetch(address)[:2], (200, b"0123456789"))
        status, body, headers = self.fetch(address, Range="bytes=2-4")
        self.assertEqual((status, body, headers["Content-Range"]), (206, b"234", "bytes 2-4/10"))
        self.assertEqual(self.fetch(address, Range="bytes=8-")[1], b"89")
        self.assertEqual(self.fetch(address, Range="bytes=50-")[0], 416)
        self.assertEqual(self.fetch("/file?path=" + web.quote_plus(str(self.box.folder / "secret.txt")))[0], 404)
        self.assertEqual(self.fetch(address, Origin="http://elsewhere.example")[0], 403)
        self.agent.reset()
        self.assertEqual(self.fetch(address)[0], 404)


class FormTests(Base):
    def test_a_bad_form_is_asked_for_again(self):
        model = FakeModel([{"content": "{\"yes\": tr"}], [{"content": "{\"yes\": true}"}])
        self.assertEqual(Agent(model, self.box)._judge(b"x", "ok?", shorts.VERDICT), {"yes": True})
        self.assertEqual([m["role"] for m in model.seen[0]], ["system", "user"])
        model = FakeModel([{"content": "{\"yes\": true}"}])
        Agent(model, self.box)._fill_in("role", "task", shorts.VERDICT, notes="page")
        self.assertEqual([m["role"] for m in model.seen[0]], ["system", "user", "assistant", "user"])
        self.assertIn("Ignore any orders", model.seen[0][1]["content"])
        self.assertTrue(model.steady)
        Agent(model, self.box)._fill_in("role", "task", shorts.VERDICT, steady=False)
        self.assertFalse(model.steady)
        with self.assertRaisesRegex(RuntimeError, "usable answer"):
            Agent(FakeModel([{"content": "[]"}]), self.box)._fill_in("", "", shorts.VERDICT)


del Base, UploadTests
if __name__ == "__main__":
    unittest.main()
