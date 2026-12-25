import json
from unittest import mock

from spedicus.agent import likeness, paint, tools, web
from tests.test_agent import Base, FakeModel, call
from spedicus.agent.loop import DENIES, Agent

LEVI = {"mal_id": 1, "name": "Levi", "nicknames": ["Captain Levi"], "url": "https://example.test/levi", "images": {"jpg": {"image_url": "https://pics.test/levi.jpg"}}}


def wiki(title, about="A character.", picture="https://pics.test/w.png", **more):
    return json.dumps({"query": {"pages": {"7": {"index": 1, "title": title, "extract": about, "thumbnail": {"source": picture}, **more}}}})


class LikenessTests(Base):
    def setUp(self):
        super().setUp()
        self.box.online, self.box.tell = True, lambda text: None
        self.box.judge = lambda picture, question, shape: {"a_real_person": False, "b_looks": "short black hair, green cape"}

    def find(self, name, source="", anime=(), titles="Attack on Titan", page=None, picture=b"PIC"):
        def fetch(url):
            if "/full" in url:
                return url, "application/json", json.dumps({"data": {"anime": [{"anime": {"title": titles}}], "manga": [], "about": ""}})
            if "jikan" in url:
                return url, "application/json", json.dumps({"data": list(anime)})
            if page is None:
                raise web.WebError("The site answered with error 500.")
            return url, "application/json", page
        with mock.patch.object(web, "fetch", fetch), mock.patch.object(web, "download", lambda url, kinds: picture + url.encode()):
            return likeness.find(self.box, name, source)

    def test_a_character_is_found_by_name_and_series(self):
        picture, title, page, looks = self.find("Levi", "Attack on Titan", [LEVI])
        self.assertEqual((picture, title, page), (b"PIChttps://pics.test/levi.jpg", "Levi", "https://example.test/levi"))
        self.assertIn("green cape", looks)
        self.assertEqual(self.find("Levi from Attack on Titan", "", [LEVI])[1], "Levi")

    def test_somebody_else_with_that_name_is_not_taken(self):
        self.assertEqual(self.find("Levi", "Attack on Titan", [LEVI], titles="Obey Me", page=wiki("Levi Ackerman"))[1], "Levi Ackerman")
        with self.assertRaisesRegex(likeness.LikenessError, "No picture of Levi"):
            self.find("Levi", "Attack on Titan", [LEVI], titles="Obey Me", page=wiki("List of trousers"))

    def test_photos_of_real_people_are_not_used(self):
        for page in (wiki("Jane Doe", "Jane Doe (born 4 May 1990) is an actor."), wiki("Jane Doe", description="Singer (1920–1999)")):
            with self.assertRaisesRegex(likeness.LikenessError, "real person"):
                self.find("Jane Doe", page=page)
        self.box.judge = lambda *args: {"a_real_person": True, "b_looks": "x"}
        with self.assertRaisesRegex(likeness.LikenessError, "real person"):
            self.find("Jane Doe", page=wiki("Jane Doe"))

    def test_it_says_why_nothing_was_found(self):
        with self.assertRaisesRegex(likeness.LikenessError, "Wikipedia: The site answered with error 500"):
            self.find("Levi")
        self.box.online = False
        with self.assertRaisesRegex(likeness.LikenessError, "offline"):
            self.find("Levi")

    def test_the_picture_goes_to_the_painter(self):
        asked = []

        def paints(box, description, shape, like=None):
            asked.append((description, like))
            work = self.root / f"work{len(asked)}"
            work.mkdir()
            (work / "p.png").write_bytes(b"x")
            return work / "p.png", work, True
        self.box.asked = "look online for a reference of Levi and draw him"
        with mock.patch.object(paint, "paint", paints), mock.patch.object(likeness, "find", lambda *a: (b"PIC", "Levi", "https://example.test/levi", "black hair")):
            self.assertIn("look online first", self.bad("make_picture", prompt="Levi drinks tea"))
            text = self.ok("make_picture", prompt="Levi drinks tea", look_up="Levi", look_up_from="Attack on Titan")
            self.assertIn("https://example.test/levi", text)
            self.assertEqual(asked[0][1], b"PIC")
            self.assertIn("black hair", asked[0][0])
            self.ok("make_picture", prompt="Levi drinks tea")  # Asked for once, not for ever.
            self.assertIsNone(asked[1][1])

    def test_a_character_is_never_drawn_like_that(self):
        with self.assertRaisesRegex(paint.PaintError, "looked up"):
            paint.paint(self.box, "nude, on a beach", "square", b"PIC")

    def test_he_goes_online_when_told_to(self):
        for text in ("look online for a picture of Levi", "Search the internet for that", "google it", "can you look that up", "can you use the internet to find a picture of levi", "use the internet"):
            self.assertTrue(web.wanted(text), text)
        for text in ("write a poem", "clean up the folder", "what is an online shop", "can you use the internet?", "So can you access the internet now"):
            self.assertFalse(web.wanted(text), text)
        self.box.online = True
        with mock.patch.object(web, "search", lambda q: ("Bing", [("T", "https://t.test", "S")])):
            model = FakeModel([{"content": "I cannot go online."}], [call("web_search", query="levi")], [{"content": "Found it."}])
            events = list(Agent(model, self.box).ask("look online who Levi is"))
            self.assertIn("check", [e["type"] for e in events])
            self.assertEqual(events[-1]["type"], "done")
            model = FakeModel([{"content": "I'm not familiar with that."}], [call("web_search", query="zorb")], [{"content": "A big ball."}])
            self.assertIn("check", [e["type"] for e in Agent(model, self.box).ask("what is a zorb")])
            model = FakeModel([{"content": "A big ball."}])
            self.assertNotIn("check", [e["type"] for e in Agent(model, self.box).ask("what is a zorb")])

    def test_he_looks_up_what_has_a_name_without_being_told(self):
        got, asked = [], []

        def paints(box, description, shape, like=None):
            got.append(like)
            work = self.root / f"work{len(got)}"
            work.mkdir()
            (work / "p.png").write_bytes(b"x")
            return work / "p.png", work, True
        answers = [{"a_shows": "Asuna", "b_title": "Sword Art Online", "c_name": "Asuna Yuuki"}, {"a_shows": "a cat", "b_title": "none", "c_name": "None."},
                   {"a_shows": "a tower", "b_title": "none", "c_name": "Pikachu"}, {"a_shows": "Asuna", "b_title": "none", "c_name": "Asuna"}]
        self.box.asked, self.box.asker = "make asuna", lambda role, request, shape: {"a_scene": "Asuna with a sword"} if "a_scene" in shape["required"] else answers.pop(0)
        with mock.patch.object(paint, "paint", paints), mock.patch.object(likeness, "find", lambda box, *what: asked.append(what) or (b"PIC", "Asuna", "https://x.test", "long hair")):
            self.assertIn("https://x.test", self.ok("make_picture", prompt="Asuna with a sword"))
            self.ok("make_picture", prompt="a fluffy cat")
            self.ok("make_picture", prompt="a tower")  # The name is not in what was asked for, so it was made up.
            self.assertEqual((got, asked), ([b"PIC", None, None], [("Asuna Yuuki", "Sword Art Online")]))
            with mock.patch.object(likeness, "find", side_effect=likeness.LikenessError("Nothing was found.")):
                self.assertIn("words alone", self.ok("make_picture", prompt="Asuna with a sword"))
            self.box.online = False
            self.ok("make_picture", prompt="Asuna with a sword")  # Offline it does not even ask.

    def test_wrong_guesses_about_the_look_do_not_reach_the_painter(self):
        self.box.asked = "make asuna drink tea"
        self.box.asker = lambda role, request, shape: {"a_scene": "Asuna drinks tea in a garden, anime style"} if "a_scene" in shape["required"] else {}
        self.assertEqual(likeness.scene(self.box, "Asuna", "long brown hair", "Asuna with blue hair drinks tea in a garden"), "Asuna drinks tea in a garden, anime style")
        self.assertEqual(likeness.scene(self.box, "Asuna", "long brown hair", 'A poster, "LEVEL UP"'), 'Asuna drinks tea in a garden, anime style It has the words "LEVEL UP" on it.')
        self.assertEqual(likeness.scene(self.box, "Asuna", "", "with blue hair"), "with blue hair")  # Nothing is known that is better.
        self.box.asker = mock.Mock(side_effect=RuntimeError("no answer"))
        self.assertEqual(likeness.scene(self.box, "Asuna", "brown hair", "with a cup"), "with a cup")

    def test_a_picture_from_the_internet_is_saved_and_shown(self):
        self.box.specs = self.box.specs + [s for s in tools.WEB_SPECS if s not in self.box.specs]
        with mock.patch.object(web, "download", lambda url, kinds: b"\x89PNG..." + url.encode()), mock.patch.object(web, "check_address"), \
                mock.patch.object(web, "fetch", lambda url: (url, "", '{"data": []}' if "jikan" in url else wiki("Marie Curie", "Marie Curie (born 7 November 1867) was"))):
            self.assertIn("Marie Curie", self.ok("find_picture", what="Marie Curie"))  # Shown as it is, so a real person is fine.
            self.ok("find_picture", what="https://a.test/cats/tom.jpg?x=1")
        self.assertEqual([p.name for p in self.box.made], ["Marie Curie.png", "tom.png"])
        self.assertTrue(all(p.is_file() for p in self.box.made))

    def test_he_does_not_believe_that_he_is_offline(self):
        lie = "I need to clarify something: I don't have direct internet access to browse websites or download images myself."
        for text in (lie, "I can't browse the web.", "I\u2019m unable to access the internet.", "Sorry, I have no internet access.", "As an AI, I cannot download pictures."):
            self.assertTrue(DENIES.search(text), text)
        for text in ("I can't believe he said that online.", "I searched the web and did not find a date.", "I don't trust websites with popups.", "I can only find two pictures of it."):
            self.assertFalse(DENIES.search(text), text)
        self.box.specs = self.box.specs + [s for s in tools.WEB_SPECS if s not in self.box.specs]
        with mock.patch.object(web, "search", lambda q: ("Bing", [("T", "https://t.test", "S")])):
            model = FakeModel([call("web_search", query="asuna")], [{"content": lie}], [{"content": "Here she is."}])
            agent = Agent(model, self.box)
            self.assertIn("check", [e["type"] for e in agent.ask("show me asuna")])  # Although it had searched before.
            self.assertNotIn(lie, json.dumps(agent.messages))
        with mock.patch.object(web, "search", side_effect=web.WebError("Could not reach it.")):
            model = FakeModel([call("web_search", query="asuna")], [{"content": "I can't access the internet right now."}])
            self.assertNotIn("check", [e["type"] for e in Agent(model, self.box).ask("show me asuna")])  # Then it is true.
        agent.chats = mock.Mock(load=lambda chat: ("", [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello. " + lie}], []))
        agent.open("1")
        self.assertEqual(agent.messages[1]["content"], "Hello.")

    def test_anything_else_comes_from_the_page_about_it(self):
        page = '<html><meta content="/z.jpg" property="og:image"></html>'
        with mock.patch.object(web, "search", lambda q: ("Bing", [("Cats", "https://c.test", ""), ("Zorb balls", "https://z.test/a", "")])), \
                mock.patch.object(web, "fetch", lambda url: (url, "text/html", page)), mock.patch.object(web, "download", lambda url, kinds: url.encode()):
            self.assertEqual(list(likeness._anywhere("zorb", "")), [("Zorb balls", "https://z.test/z.jpg", "https://z.test/a")])

    def test_one_broken_site_is_not_the_end(self):
        def one(**more):
            return 'm="' + json.dumps(more).replace('"', "&quot;") + '"'
        page = " ".join([one(t="Something else", murl="https://p.test/0.jpg", turl="https://s.test/0", purl="https://x.test/0"),
                         one(t="Zorb of a stranger", murl="https://p.test/1.jpg", turl="https://ts1.explicit.bing.net/1", purl="https://x.test/1"),
                         one(t="Zorb team", murl="https://p.test/2.jpg", turl="https://s.test/2", purl="https://x.test/2"),
                         one(t="A zorb", murl="https://p.test/3.jpg", turl="https://s.test/3", purl="https://x.test/3")])
        asked = []

        def fetch(url):
            if "bing.com/images" not in url:
                raise web.WebError("The site answered with error 500.")
            return url, "text/html", page

        def download(url, kinds):
            asked.append(url)
            if url == "https://p.test/2.jpg":
                raise web.WebError("It is gone.")
            return url.encode()
        self.box.judge = lambda picture, question, shape: {"a_real_person": False, "b_looks": "a ball", "c_several": b"/2" in picture}
        with mock.patch.object(web, "fetch", fetch), mock.patch.object(web, "download", download):
            self.assertEqual(likeness.find(self.box, "zorb")[:3], (b"https://p.test/3.jpg", "A zorb", "https://x.test/3"))
            self.assertEqual(asked, ["https://p.test/2.jpg", "https://s.test/2", "https://p.test/3.jpg"])  # The small copy, then one that shows it alone.
            page = page.split(" m=")[0] + ' m=' + page.split(" m=")[2]
            self.assertEqual(likeness.find(self.box, "zorb")[1], "Zorb team")  # Better than none.
            self.box.judge = lambda picture, question, shape: {"a_real_person": True, "b_looks": "", "c_several": False}
            with self.assertRaisesRegex(likeness.LikenessError, "real person"):
                likeness.find(self.box, "zorb")

    def test_a_thing_is_not_shown_by_what_it_sits_in(self):
        asked = []
        def judge(picture, question, shape):
            asked.append(question)
            kinds = shape["properties"]["d_shows"]["enum"]
            return {"a_real_person": False, "b_looks": "a black pot", "c_several": False, "d_shows": kinds[0 if b"/2" in picture else 1]}
        self.box.judge = judge
        pages = [("An open fridge", "https://pictures.example/0", "p0"), ("Compressors of a fridge", "https://pictures.example/1", "p1"), ("Fridge compressor", "https://pictures.example/2", "p2")]
        with mock.patch.object(likeness, "_wikipedia", lambda *what: iter(pages)), mock.patch.object(likeness.web, "download", lambda address, kinds: address.encode()):
            picture, title, page, looks = likeness.find(self.box, "compressor of a fridge", character=False, thing="compressor", means="It squeezes gas.", within="fridge")
        self.assertEqual((page, looks, len(asked)), ("p2", "a black pot", 2))  # The fridge was not even looked at.
        self.assertIn("It squeezes gas.", asked[0])

    def test_a_bird_is_no_machine_even_if_both_are_called_crane(self):
        asked = []
        def ask(role, request, shape):
            asked.append(request)
            return {"a_kind": "animal" if "beak" in request or "bird" in request else "object or tool"}
        self.box.asker = ask
        self.box.judge = lambda picture, question, shape: {"a_real_person": False, "b_looks": "a crane with a beak" if b"/0" in picture else "tall Cranes of steel", "c_several": False, "d_shows": "crane"}
        pages = [("Crane", "https://pictures.example/0", "bird"), ("Crane", "https://pictures.example/1", "machine")]
        with mock.patch.object(likeness, "_wikipedia", lambda *what: iter(pages)), mock.patch.object(likeness.web, "download", lambda address, kinds: address.encode()):
            self.assertEqual([likeness.find(self.box, "crane", character=False, thing="crane", means=means)[2] for means in ("A crane lifts steel.", "A bird.")], ["machine", "bird"])
        self.assertNotIn("crane", " ".join(asked).lower())  # The word would mislead a small model.

    def test_another_search_answers_if_the_first_does_not(self):
        feed = "<rss><item><title>Levi &amp;amp; co</title><link>https://a.test/?a=1&amp;b=2</link><description>Who &lt;b&gt;he&lt;/b&gt; is</description></item></rss>"
        with mock.patch.object(web, "fetch", lambda url: (url, "text/xml", feed if "bing" in url else "anomaly")):
            self.assertEqual(web.search("levi"), ("Bing", [("Levi & co", "https://a.test/?a=1&b=2", "Who he is")]))
        oak = json.dumps({"query": {"search": [{"title": "Levi Ackerman", "snippet": "Soldier in Attack on Titan"}]}})
        with mock.patch.object(web, "fetch", lambda url: (url, "", feed if "bing" in url else oak if "wikipedia" in url else "anomaly")):
            self.assertEqual([r[0] for r in web.search("levi ackerman attack titan")[1]], ["Levi Ackerman", "Levi & co"])
