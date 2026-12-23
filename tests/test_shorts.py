import json
import os
import re
import shutil
import unittest
from unittest import mock

from spedicus.agent import shorts, web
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

    def line(self, *answers, yes=lambda data: True):
        answers = list(answers)
        temp = self.root / "temp"
        temp.mkdir(exist_ok=True)
        return shorts.Line(self.box, lambda *a, **k: json.loads(json.dumps(answers.pop(0))),
                           lambda data, question, shape: {"yes": yes(data)}, temp)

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
        line = self.line(yes=lambda data: data != b"map")
        with mock.patch.object(shorts, "find_pictures", pages.get), \
                mock.patch.object(web, "download", lambda address: address.encode()):
            got = line.pictures(SCRIPT["lines"], "")
        self.assertEqual([credit for _, credit in got], ["2", "2", "2", "3"])
        self.assertEqual(got[0][0].read_bytes(), b"good")

    def test_a_site_that_is_down_is_not_asked_for_ever(self):
        asked = []

        def down(words):
            asked.append(words)
            raise web.WebError("no")
        lines = [{"say": "x", "show": str(n)} for n in range(8)]
        line = self.line()
        with mock.patch.object(shorts, "find_pictures", down):
            self.assertEqual(line.pictures(lines, ""), [(None, "")] * 8)
        self.assertEqual(len(asked), 2)
        self.assertIn("colored backgrounds", line.notes[0])

    def test_doubtful_lines_are_rewritten_or_left_out(self):
        def wrong(**better):
            return {"lines": [{"line": n, "notes": "", "right": f"n{n}" not in better, "truth": better.get(f"n{n}", "")}
                              for n in (1, 2, 3, 4, 5, 99)]}
        script = json.loads(json.dumps(SCRIPT))
        line = self.line(wrong(n2="It also has blue blood.", n99="x"), wrong())
        self.assertEqual([l["say"] for l in line.check(script, "notes")["lines"]][1], "It also has blue blood.")
        self.assertEqual(line.notes, [])
        # The caption is checked too.
        line = self.line(wrong(n5="One heart stops."), wrong(), wrong(n5=""), wrong(n5=""))
        for caption in ("One heart stops.", SCRIPT["title"]):
            script = line.check(json.loads(json.dumps(SCRIPT)), "notes")
            self.assertEqual((script["caption"], len(script["lines"]), line.notes), (caption, 4, []))
        line = self.line(wrong(n2=""), wrong(n2=""), wrong(n1="", n2=""), wrong(n1="", n2=""))
        script = line.check(json.loads(json.dumps(SCRIPT)), "")
        self.assertEqual(len(script["lines"]), 3)
        self.assertIn("nine lives", line.notes[0])
        self.assertEqual(len(line.check(script, "notes")["lines"]), 3)
        self.assertIn("Check the script", line.notes[1])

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
        self.box.asker = lambda role, request, shape: {"title": "Tea: a test/try", "caption": "Cap.",
                                                       "hashtags": ["tea time"], "show": ["tea"]}
        self.box.judge = None
        with mock.patch.object(shorts, "find_pictures", side_effect=web.WebError("no")):
            text = self.ok("make_short", topic="tea", script="Tea is old. People drink it hot, or cold.")
        folder = self.box.folder / "Shorts" / "Tea a testtry"
        self.assertGreater((folder / "video.mp4").stat().st_size, 50_000)
        self.assertEqual(self.box.made, [folder / "video.mp4"])
        if os.environ.get("SPEDICUS_SAMPLE"):  # So that a person can look at it.
            shutil.copy(folder / "video.mp4", os.environ["SPEDICUS_SAMPLE"])
        self.assertIn("#teatime", (folder / "post.txt").read_text(encoding="utf-8"))
        self.assertEqual((folder / "script.txt").read_text(encoding="utf-8"),
                         "Tea is old.\nPeople drink it hot, or cold.\n")
        self.assertIn("colored backgrounds", text)
        self.assertTrue(re.search(r"Made a [3-8] second video", text), text)
        self.assertIn("no voice called zork", self.bad("make_short", topic="tea", script="Hi there.", voice="zork"))
        line = self.line()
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
        with self.assertRaisesRegex(RuntimeError, "usable answer"):
            Agent(FakeModel([{"content": "[]"}]), self.box)._fill_in("", "", shorts.VERDICT)


del Base, UploadTests
if __name__ == "__main__":
    unittest.main()
