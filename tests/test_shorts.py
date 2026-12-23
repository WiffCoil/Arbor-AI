import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest
import wave
from unittest import mock

from spedicus.agent import addons, art, paint, shorts, sound, web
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
        line.research, line.check = lambda topic: "notes", check
        line.write = lambda *args: asked.append(args) or SCRIPT
        line.speak = lambda lines, voice: [{"lasts": 2, "pauses": []}] * 4
        line.pictures = lambda lines, place, look: [(None, "")] * 4
        line.edit, line.inspect, line.pack = lambda *args: None, lambda *args: 8, lambda *args: self.root
        line.make("octopus", 20, "", "", "heart")
        self.assertEqual(asked, [("octopus", 20, "notes"), ("octopus", 20, "notes", ["It has nine lives."])])
        self.assertEqual(line.notes, ["check 2"])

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
        self.assertEqual([round(a["from"], 2) for a in scene["art"]], [0, 1.65, 1.8])
        self.assertEqual([a.get("stop") for a in scene["art"]], [None, None, 4])
        alone = {"art": [heart(True)]}  # It beats once before it stops.
        art.in_step(alone, [("The", 0, 0.1), ("heart", 0.1, 0.3), ("stops", 0.3, 0.6), ("when", 0.6, 1), ("swimming.", 1, 2)])
        self.assertEqual(alone["art"][0]["stop"], 0.9)
        late = {"art": [heart(True), {"name": "volcano", "stops": False}, {"name": "rocket", "stops": False}]}
        art.in_step(late, [("It", 0, 0.5), ("rests:", 0.5, 1), ("volcano", 1, 1.2)])
        self.assertEqual([round(a["from"], 2) for a in late["art"]], [0, 0.3, 0.3])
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
                mock.patch.object(web, "read", lambda a: (a, {"b": "Flamingo"}.get(a, "Other"), texts[a])):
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

    LOOKS = {"looks": "a plump orange octopus with big eyes.", "name": "octopus"}

    def paint(self, line, fails=(), card=True, look="painted", lines=SCRIPT["lines"]):
        """What `line` shows, with the picture program replaced by a stand-in: (pictures, descriptions)."""
        asked = []

        def stand_in(box, description, shape):
            asked.append(description)
            self.assertEqual(shape, "tall")
            box.tell("Making the picture.")
            if len(asked) in fails:
                raise fails[len(asked)]
            work = pathlib.Path(tempfile.mkdtemp(dir=self.root / "work"))
            (work / "picture.png").write_bytes(b"picture %d" % len(asked))
            return work / "picture.png", work, card
        (self.root / "work").mkdir(exist_ok=True)
        with mock.patch.object(paint, "paint", stand_in):
            got = line.pictures(lines, "", look)
        self.assertFalse(list((self.root / "work").iterdir()))  # Nothing is left behind.
        return got, asked

    def test_a_picture_is_painted_for_each_line(self):
        scenes = [{"scene": s} for s in ("An octopus by a sign that says \"HELLO\".", "", "Two octopuses swim.", "The sea floor.")]
        line = self.line(self.LOOKS, *scenes)
        line.judge = self.box.looker = mock.Mock(side_effect=AssertionError)  # Not evidence, so nobody judges it.
        with mock.patch.object(shorts, "find_pictures", side_effect=AssertionError):
            got, asked = self.paint(line)
        self.assertEqual([(f.name, f.read_bytes()) for f, _ in got], [(f"painted{n}.png", b"picture %d" % (n + 1)) for n in range(4)])
        # The octopus is described in the same words wherever it is seen. The second line falls back to its few words.
        self.assertEqual(["plump orange octopus with big eyes. Style" in a for a in asked], [True, True, True, False])
        self.assertTrue(all(shorts.CARTOON in a and "without any text" in a and '"' not in a for a in asked))
        self.assertEqual({credit for _, credit in got}, {shorts.PAINTED})
        self.assertNotIn("Wikimedia", shorts.PAINTED)
        self.assertEqual((line.notes, line.checked, line.sources), ([], [], []))
        # First every description, then every picture.
        self.assertEqual([t[:12] for t in self.told], ["5. Planning "] * 5 + ["5. Picture 1", "5. Picture 2", "5. Picture 3", "5. Picture 4"])
        got, asked = self.paint(self.line(self.LOOKS, *scenes), look="Painted: watercolor")
        self.assertTrue(all("Style: watercolor." in a and shorts.CARTOON not in a for a in asked))

    def test_a_picture_that_fails_is_animated(self):
        self.box.online = False
        scenes, plan = [{"scene": "The sea."}] * 4, {"lines": [{"motion": "pop", "place": "ocean", "things": []}] * 4}
        line = self.line(self.LOOKS, *scenes, plan)
        got, asked = self.paint(line, {2: paint.PaintError("It broke.")}, card=False)
        self.assertEqual([isinstance(f, dict) for f, _ in got], [False, True, False, False])
        self.assertIn("No graphics card", line.notes[0])
        self.assertEqual(line.notes[1], "1 of the 4 pictures could not be painted, so those lines are animated. It broke.")
        self.assertEqual([credit for _, credit in got], [shorts.PAINTED, "", shorts.PAINTED, shorts.PAINTED])
        # If it cannot work at all, it is not tried for every line.
        line = self.line(self.LOOKS, *scenes, plan)
        got, asked = self.paint(line, dict.fromkeys(range(1, 9), addons.AddonError("Not installed.")))
        self.assertEqual((len(asked), [isinstance(f, dict) for f, _ in got]), (2, [True] * 4))
        self.assertIn("4 of the 4 pictures", line.notes[0])
        self.assertNotIn("photos", " ".join(line.notes))
        # An answer that cannot be used costs a description, not the video.
        line = self.line(plan)
        useful, line.ask = line.ask, lambda role, request, shape, **more: useful(role, request, shape) if shape is art.PLAN else (
            _ for _ in ()).throw(RuntimeError("The model did not give a usable answer."))
        self.assertTrue(self.paint(line)[1][3].startswith("sea floor. Style: "))

    def test_a_painted_picture_is_made_to_move(self):
        scenes = [{"scene": f"Sea {n}.", "moves": f"The octopus jumps {n} times."} for n in range(4)]
        for fails, moving in (((), [0, 1, 2, 3]), ((1,), [0, 2, 3]), ((1, 2, 3), [0])):
            line, asked = self.line(self.LOOKS, *scenes), []
            line.lasts = {0: 2.5, 1: 3.5}

            def move(box, picture, description, seconds):
                asked.append((picture.name, seconds))
                self.assertIn(f"The octopus jumps {picture.stem[-1]} times.", description)
                if int(picture.stem[-1]) in fails:
                    raise paint.PaintError("It broke.")
                work = pathlib.Path(tempfile.mkdtemp(dir=self.root / "work"))
                (work / "clip.avi").write_bytes(b"clip")
                return work / "clip.avi", work, 2.75, True
            with mock.patch.object(paint, "move", move):
                got, _ = self.paint(line, look="video: clay")
            self.assertEqual([n for n, (f, _) in enumerate(got) if f.name == f"moving{n}.avi"], moving)
            self.assertEqual([n for n, (_, credit) in enumerate(got) if credit == shorts.ACTING], moving)
            self.assertEqual(asked[:2], [("painted0.png", 2.5), ("painted1.png", 3.5)])
            self.assertEqual(len(asked), 3 if len(fails) == 3 else 4)  # Two in a row, and it stops trying.
            self.assertEqual([n.split(" scenes")[0] for n in line.notes], [f"{4 - len(moving)} of the 4"] if fails else [])

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_a_clip_is_slowed_down_to_its_line(self):
        line = self.line()
        line._program = lambda: shutil.which("ffmpeg")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=96x168:r=16", "-frames:v", "33", "-c:v", "mjpeg",
                        line.temp / "moving0.avi"], check=True)
        line.useful = {0: (33 - paint.SETTLES) / paint.PACE}
        for frames in (20, 90):  # Shorter and longer than the clip.
            line.scene(0, line.temp / "moving0.avi", frames)
            said = subprocess.run(["ffmpeg", "-i", line.temp / "scene0.mp4", "-f", "null", "-"], capture_output=True, text=True).stderr
            self.assertIn("1080x1920", said)
            self.assertEqual(re.findall(r"frame=\s*(\d+)", said)[-1], str(frames))

    def test_stop_ends_the_painting(self):
        scenes = [{"scene": "The sea."}] * 4
        for when in ("describing", "painting"):
            line = self.line(self.LOOKS, *scenes)
            self.box.stopping.clear()
            asked, answer = [], line.ask

            def ask(role, request, shape, **more):
                if when == "describing":
                    self.box.stopping.set()
                    raise RuntimeError("Stopped by the user.")
                return answer(role, request, shape)

            def stand_in(box, description, shape):
                asked.append(description)
                box.stopping.set()
                raise addons.AddonError("Stopped by the user.")
            line.ask = ask
            with mock.patch.object(paint, "paint", stand_in), self.assertRaisesRegex(shorts.ShortError, "Stopped"):
                line.pictures(SCRIPT["lines"], "", "painted")
            self.assertEqual(len(asked), int(when == "painting"))
        self.box.stopping.clear()

    def test_the_post_says_who_made_the_pictures(self):
        line = self.line()
        line.sure = True
        line.temp.joinpath("video.mp4").write_bytes(b"x")
        post = (line.pack(SCRIPT, line.temp / "video.mp4", [shorts.PAINTED]) / "post.txt").read_text(encoding="utf-8")
        self.assertIn("Made with AI", post)
        self.assertNotRegex(post, "Wikimedia|CC BY|Google")

    def test_a_story_keeps_its_form(self):
        start = {"rule": "Everybody they all walks backwards.", "hero": "A tired woman in a green coat."}
        rest = {"examples": ["The baker walks backwards into his oven.", "The baker walks backwards into his oven.",
                             "The bus drives backwards to school."],
                "title": "Backwards", "post": "Do not look.", "hashtags": ["story"]}
        wrong, last = [{"instead": "I walk " + how, "ending": "And they elected me mayor."} for how in ("backwards.", "forwards.")]
        twice = {"instead": "I walk forwards.", "ending": "And I walk forwards."}
        # A hero who follows the rule, and one who says the same thing twice, are sent back.
        line = self.line(start, rest, wrong, {"yes": True}, twice, last, {"yes": False})
        script = line.tell_story("a video about shoes, with huss huss huss", 15)
        self.assertEqual([l["say"] for l in script["lines"]], [
            "In this town, everybody walks backwards.", "The baker walks backwards into his oven.", "The bus drives backwards to school.",
            "Except me. Huss, huss, huss.", "I walk forwards.", "And they elected me mayor."])
        self.assertEqual(self.line(start, rest, last, {"yes": False}).tell_story("in this school everybody sleeps", 15)["lines"][0]["say"],
                         "In this school, everybody walks backwards.")
        # The hero looks the same everywhere, and is never called a hero, which would be painted with a cape.
        scenes = [{"scene": s} for s in ["People in a street."] * 3 + ["The narrator stands still."] * 3]
        line.ask = self.line(*scenes).ask
        described = [d for d, _ in line.describe(script["lines"], "clay")]
        self.assertEqual(["tired woman in a green coat" in d for d in described], [False] * 3 + [True] * 3)
        self.assertNotRegex(" ".join(described), "(?i)narrator|hero")

    def test_a_longer_story_gets_more_examples(self):
        def some(*who):
            return [f"The {w} walks backwards into a very deep lake on a cold Monday." for w in who]
        line = self.line({"rule": "walks backwards", "hero": "A man in red."},
                         {"examples": some("baker"), "title": "T", "post": "P", "hashtags": []},
                         {"examples": ["The mayor marries a lamp. Two dogs vote for a chair in the rain, facing home."] * 2},
                         {"examples": ["Every single police car chases itself around the block until the moon gets dizzy tonight."]},
                         {"instead": "I walk forwards.", "ending": "And they elected me mayor."}, {"yes": False})
        lines = [l["say"] for l in line.tell_story("shoes", 25)["lines"]]
        self.assertEqual(lines[1:-3], [some("baker")[0], "The mayor marries a lamp.", "Two dogs vote for a chair in the rain, facing home.",
                                       "Every single police car chases itself around the block until the moon gets dizzy tonight."])

    def test_a_story_is_not_checked_and_says_so(self):
        line, seen = self.line(), {}
        script = {**SCRIPT, "caption": "x"}
        for part in ("research", "check", "write"):
            setattr(line, part, mock.Mock(side_effect=AssertionError))
        line.tell_story = lambda topic, seconds: setattr(line, "hero", "A girl with a hat") or script
        line.speak = lambda lines, voice: seen.update(voice=voice) or [{"lasts": 1}] * len(lines)
        line.pictures = lambda lines, place, look: seen.update(look=look) or [(None, "")] * len(lines)
        line.edit, line.inspect, line.pack = mock.Mock(), mock.Mock(return_value=9), mock.Mock()
        line.make("x", 15, "", "", "", story=True)
        self.assertEqual(seen, {"voice": "bella", "look": f"video: {shorts.BLOCKS}"})
        self.assertEqual(line.report(), shorts.MADE_UP + "\n")
        self.assertFalse(line.report().startswith(shorts.UNCONFIRMED))  # So it can be posted.

    def test_the_users_words_decide_the_kind_and_the_style(self):
        for asked, args, story, look in (
                ("make a video like the viral in this town ones", {"look": "photos", "voice": "bella"}, True, "video"),
                ("an in this town story with still pictures", {}, True, "painted"),
                ("in this school everybody sleeps", {"kind": "facts"}, True, "video"),
                ("a video about the oldest house in this city", {}, False, "animated"),
                ("a funny made-up one", {"kind": "story", "look": "photos"}, True, "video"),
                ("an in this town story with real photos", {"look": "photos"}, True, "photos"),
                ("paint cartoon pictures", {"look": "painted: watercolor"}, False, "painted"),
                ("paint it in watercolor", {"look": "painted: watercolor"}, False, "painted: watercolor")):
            got = []

            def make(line, topic, seconds, words, place, voice, look, music, story):
                self.assertEqual(seconds, 35 if story else 15)
                got.extend((story, look))
                self.assertEqual(voice, "")
                return self.root, {"title": "T", "lines": []}, 15
            self.box.asked = asked
            with mock.patch.object(shorts.Line, "make", make):
                said = self.box.make_short("things", seconds=15, **args)
            self.assertEqual(got, [story, look], asked)
            self.assertEqual("made up" in said, story)
        # A length that the user gives is kept.
        self.box.asked = "an in this town video of 20 seconds"
        with mock.patch.object(shorts.Line, "make", side_effect=shorts.ShortError("x")) as made, self.assertRaises(shorts.ShortError):
            self.box.make_short("things", seconds=20)
        self.assertEqual(made.call_args[0][1], 20)

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_a_painted_picture_fills_the_screen(self):
        line = self.line()
        line._program = lambda: shutil.which("ffmpeg")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=384x672,format=rgb24", "-frames:v", "1",
                        line.temp / "painted0.png"], check=True)
        line.scene(0, line.temp / "painted0.png", 3)
        # The top line is as red as the rest: no dark blurred edge, which photos get.
        top = subprocess.run(["ffmpeg", "-v", "error", "-i", line.temp / "scene0.mp4", "-vf", "crop=2:2:540:0,format=rgb24", "-frames:v",
                              "1", "-f", "rawvideo", "-"], check=True, capture_output=True).stdout
        self.assertGreater(top[0], 230)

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
        with mock.patch.object(web, "search", side_effect=web.WebError("no")):
            text = self.ok("make_short", topic="tea", script="Tea is old. People drink it hot, or cold.")
        folder = self.box.folder / "Shorts" / "Tea a testtry"
        self.assertGreater((folder / "video.mp4").stat().st_size, 50_000)
        self.assertEqual(self.box.made, [folder / "video.mp4"])
        if os.environ.get("SPEDICUS_SAMPLE"):  # So that a person can look at it.
            shutil.copy(folder / "video.mp4", os.environ["SPEDICUS_SAMPLE"])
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
        self.assertEqual([e["type"] for e in events], ["tool", "result", "file", "text", "done"])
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
