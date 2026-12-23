import http.client
import http.server
import json
import threading
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from spedicus.agent import shorts, youtube
from tests.test_agent import Base
from tests.test_reading import UploadTests

CLIENT = json.dumps({"installed": {"client_id": "me.apps", "client_secret": "shh"}})


class Google:
    """Answers the way Google's documentation says it does."""

    def __init__(self, test):
        google, self.got, self.about, self.tokens, self.trouble = self, b"", None, [], []

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def answer(self, status, body=b"", **headers):
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if self.path == "/token":
                    form = {k: v[0] for k, v in parse_qs(body.decode()).items()}
                    google.tokens.append(form)
                    if form.get("refresh_token") == "old":
                        return self.answer(400, {"error": "invalid_grant", "error_description": "Expired."})
                    return self.answer(200, {"access_token": "pass", "refresh_token": "keep", "scope": youtube.SCOPE})
                if self.headers["Authorization"] != "Bearer pass":
                    return self.answer(401, {"error": {"message": "No.", "errors": [{"reason": "authError"}]}})
                google.about, google.size = json.loads(body), int(self.headers["X-Upload-Content-Length"])
                self.answer(200, Location=f"{google.address}/session")

            def do_PUT(self):
                piece = self.rfile.read(int(self.headers["Content-Length"]))
                if google.trouble:
                    keep, status = google.trouble.pop(0)
                    google.got += piece[:keep]
                    return self.answer(status, {"error": {"message": "Busy.", "errors": [{"reason": "backendError"}]}})
                if piece:
                    first = int(self.headers["Content-Range"].split()[1].split("-")[0])
                    test.assertEqual(first, len(google.got))
                    google.got += piece
                if len(google.got) == google.size:
                    return self.answer(201, {"id": "abc123"})
                self.answer(308, **({"Range": f"bytes=0-{len(google.got) - 1}"} if google.got else {}))

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{server.server_address[1]}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        test.addCleanup(server.server_close)
        test.addCleanup(server.shutdown)
        for name, value in (("TOKEN", "/token"), ("REVOKE", "/token"), ("UPLOAD", "/upload")):
            patch = mock.patch.object(youtube, name, self.address + value)
            patch.start()
            test.addCleanup(patch.stop)


class PostTests(Base):
    def setUp(self):
        super().setUp()
        self.google = Google(self)
        folder = self.box.folder / "Shorts" / "Hearts"
        folder.mkdir(parents=True)
        self.film = bytes(range(256)) * 100
        (folder / "video.mp4").write_bytes(self.film)
        (folder / "post.txt").write_text("Three <hearts>\n\nOdd but true.\n\n#ocean\n", encoding="utf-8")
        for patch in (mock.patch.object(youtube, "PIECE", 10_000), mock.patch.object(youtube.time, "sleep")):
            patch.start()
            self.addCleanup(patch.stop)

        self.box.asked = "Post it again"

    def connect(self, refresh="keep"):
        self.box.youtube._save({"id": "me.apps", "secret": "shh", "refresh": refresh})

    def test_posting(self):
        self.assertIn("open Settings", self.bad("post_video", video="Shorts/Hearts/video.mp4", visibility="public"))
        self.connect()
        self.assertIn("https://youtu.be/abc123", self.ok("post_video", video="Shorts/Hearts", visibility="public"))
        self.assertEqual(self.google.got, self.film)
        self.assertEqual(self.google.about["snippet"], {"title": "Three hearts", "description": "Odd but true.\n\n#ocean"})
        self.assertEqual(self.google.about["status"]["privacyStatus"], "public")
        self.assertIs(self.google.about["status"]["containsSyntheticMedia"], True)
        self.google.got = b""
        self.assertIn("Already posted", self.bad("post_video", video="Shorts/Hearts", visibility="public"))
        self.ok("post_video", video="Shorts/Hearts", visibility="private", again=True)
        self.assertIn("Visibility", self.bad("post_video", video="Shorts/Hearts", visibility="everyone", again=True))

    def test_the_users_word_counts(self):
        self.connect()

        def posted(asked, **args):
            self.box.asked, self.google.got = asked, b""
            text = self.ok("post_video", video="Shorts/Hearts", **args)
            return self.google.about["status"]["privacyStatus"], "as " + self.google.about["status"]["privacyStatus"] in text
        self.assertEqual(posted("Post it privately", visibility="public"), ("private", True))
        self.assertEqual(posted("Again, but not private: public", visibility="public", again=True), ("public", True))
        self.box.asked = "Is it posted?"
        self.assertIn("Already", self.bad("post_video", video="Shorts/Hearts", visibility="public", again="false"))
        self.assertIn("Already", self.bad("post_video", video="Shorts/Hearts", visibility="public", again=True))
        self.box.asked = "Put it up unlisted"
        self.assertIn("Already", self.bad("post_video", video="Shorts/Hearts", visibility="unlisted", again=True))
        self.box.turn += 1  # The user was asked, and agrees without saying who may see it.
        self.assertEqual(posted("Yes", visibility="public", again=True), ("unlisted", True))

    def test_unconfirmed_facts_are_not_posted(self):
        self.connect()
        facts = self.box.folder / "Shorts/Hearts/facts.txt"
        facts.write_text(f"{shorts.UNCONFIRMED}\n\nOK: Fine.\nNOT CONFIRMED: It has nine lives.\n", encoding="utf-8")
        problem = self.bad("post_video", video="Shorts/Hearts", visibility="public")
        self.assertIn("nine lives", problem)
        self.assertNotIn("Fine", problem)
        self.assertEqual(self.google.got, b"")
        # The model cannot agree for the user, and "false" is not a yes.
        self.assertIn("nine lives", self.bad("post_video", video="Shorts/Hearts", visibility="public", unconfirmed=True))
        self.box.turn += 1
        self.assertIn("nine lives", self.bad("post_video", video="Shorts/Hearts", visibility="public", unconfirmed="false"))
        self.ok("post_video", video="Shorts/Hearts", visibility="public", unconfirmed=True)
        facts.write_text(shorts.CONFIRMED, encoding="utf-8")
        self.google.got = b""
        self.ok("post_video", video="Shorts/Hearts", visibility="public", again=True)

    def test_it_goes_on_after_trouble(self):
        self.connect()
        self.google.trouble = [(0, 503), (0, 500), (0, 503)]
        self.ok("post_video", video="Shorts/Hearts/video.mp4", visibility="public")
        self.assertEqual(self.google.got, self.film)
        self.google.got, self.google.trouble = b"", [(4000, 503)]  # Part of it arrived.
        self.ok("post_video", video="Shorts/Hearts/video.mp4", visibility="public", again=True)
        self.assertEqual(self.google.got, self.film)
        self.google.got, self.google.trouble = b"", [(0, 503)] * 9
        self.assertIn("error 503", self.bad("post_video", video="Shorts/Hearts/video.mp4", visibility="public", again=True))

    def test_problems_are_said_plainly(self):
        self.connect("old")
        self.assertIn("Connect YouTube again", self.bad("post_video", video="Shorts/Hearts", visibility="public"))
        self.connect()
        self.google.trouble = [(0, 403)]
        self.assertIn("Google refused with error 403. Busy.", self.bad("post_video", video="Shorts/Hearts", visibility="public"))
        self.assertFalse((self.box.folder / "Shorts/Hearts/video posted.txt").exists())
        (self.box.folder / "Shorts/Hearts/post.txt").unlink()
        self.assertIn("no post.txt", self.bad("post_video", video="Shorts/Hearts", visibility="public"))
        self.assertIn("no video", self.bad("post_video", video="Shorts/Other/video.mp4", visibility="public"))


class SignInTests(UploadTests):
    test_upload = None

    def send(self, path, body=None, owner=True):
        port = self.server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        conn.request("GET" if body is None else "POST", path, body and json.dumps(body),
                     {"Content-Type": "application/json", **({"Origin": f"http://127.0.0.1:{port}"} if owner else {})})
        reply = conn.getresponse()
        return reply.status, reply.read().decode()

    def test_signing_in_and_out(self):
        google = Google(self)
        self.assertEqual(self.send("/api/youtube", {"client": "{}"})[0], 400)
        for own in ({"client": CLIENT}, {"x": 1}):  # A bot may not put its own account there, or sign the user out.
            self.assertEqual(self.send("/api/youtube", own, owner=False)[0], 403)
        address = json.loads(self.send("/api/youtube", {"client": CLIENT})[1])["address"]
        asked = {k: v[0] for k, v in parse_qs(urlsplit(address).query).items()}
        self.assertTrue(address.startswith("https://accounts.google.com/"))
        self.assertEqual((asked["scope"], asked["client_id"]), (youtube.SCOPE, "me.apps"))
        self.assertIn("not finished", self.send("/youtube?state=guess&code=x")[1])
        self.assertIn("not finished", self.send(f"/youtube?state={asked['state']}&error=access_denied")[1])
        self.assertFalse(json.loads(self.send("/api/state")[1])["youtube"])
        self.assertIn("is connected", self.send(f"/youtube?state={asked['state']}&code=yes")[1])
        self.assertEqual(google.tokens[0]["redirect_uri"], asked["redirect_uri"])
        challenge = youtube.hashlib.sha256(google.tokens[0]["code_verifier"].encode()).digest()
        self.assertEqual(youtube.base64.urlsafe_b64encode(challenge).decode().rstrip("="), asked["code_challenge"])
        self.assertTrue(json.loads(self.send("/api/state")[1])["youtube"])
        self.assertIn("not finished", self.send(f"/youtube?state={asked['state']}&code=yes")[1])  # Works once.
        self.assertEqual(self.send("/api/youtube", {"x": 1})[0], 200)
        self.assertFalse(self.box.youtube.path.exists())
        self.assertEqual(google.tokens[-1]["token"], "keep")


del Base, UploadTests
if __name__ == "__main__":
    unittest.main()
