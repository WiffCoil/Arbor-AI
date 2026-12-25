import http.client
import json
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

from spedicus.agent import addons, ear
from spedicus.agent.loop import Agent
from spedicus.agent.server import make_server
from spedicus.agent.tools import Toolbox

# Stands in for the model: it "hears" the bytes of the file as text.
FAKE = """
import json, sys
print(json.dumps({"ready": True}), flush=True)
for line in sys.stdin:
    said = open(line.strip(), "rb").read().decode()
    if said == "die":
        sys.exit("out of memory")
    print(json.dumps({"error": "bad sound"} if said == "bad" else {"text": said}), flush=True)
"""


class EarTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "é"
        self.home.mkdir()
        (self.home / "fake.py").write_text(FAKE)
        for patch in (mock.patch.object(addons, "get", side_effect=self.get), mock.patch.object(ear.Ear, "worker", self.home / "fake.py")):
            patch.start()
            self.addCleanup(patch.stop)
        self.online, self.fetched = True, []

    def get(self, home, name, stopping, online=True, tell=None):
        self.fetched.append(name)
        if not online:
            raise addons.AddonError("Spedicus is offline.")
        return self.home

    def make(self):
        made = ear.Ear(types.SimpleNamespace(home=self.home, online=self.online))
        self.addCleanup(made.close)
        return made

    def test_hears_and_knows_his_name(self):
        him = self.make()
        him.ready()
        for said, text in (("Hey Spartacus, make a picture.", "Hey Spedicus, make a picture."), ("Speticus. Spadicus? Speedicus!", "Spedicus. Spedicus? Spedicus!"),
                           ("That is specific, special and suspicious.", "That is specific, special and suspicious."), ("", "")):
            self.assertEqual(him.hear(said.encode()), text)
        self.assertEqual(self.fetched, ["ear", "ear-model"])  # It started once.

    def test_goes_on_after_trouble(self):
        him = self.make()
        with self.assertRaisesRegex(ear.EarError, "bad sound"):
            him.hear(b"bad")
        with self.assertRaisesRegex(ear.EarError, "out of memory"):
            him.hear(b"die")
        self.assertEqual(him.hear(b"still here"), "still here")

    def test_sleeps_when_nobody_talks(self):
        him = self.make()
        with mock.patch.object(ear, "IDLE", 0.05):
            him.hear(b"hi")
            program = him.program
            program.wait(10)
        self.assertEqual(him.hear(b"hello"), "hello")

    def test_says_why_it_cannot(self):
        self.online = False
        with self.assertRaisesRegex(ear.EarError, "offline"):
            self.make().ready()

    def test_only_the_page_can_send_sound(self):
        agent = Agent(mock.Mock(model="m", speed=None), Toolbox(self.home / "work", self.home / "data"))
        server = make_server(agent, 0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]

        def post(sound, origin=f"http://127.0.0.1:{port}", kind="audio/wav"):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
            self.addCleanup(conn.close)
            conn.request("POST", "/api/hear", sound, {"Content-Type": kind, **({"Origin": origin} if origin else {})})
            reply = conn.getresponse()
            return reply.status, json.loads(reply.read())
        self.assertEqual(post(b""), (200, {}))
        self.assertEqual(post(b"hello"), (200, {"text": "hello"}))
        self.assertEqual(post(b"bad"), (400, {"error": "bad sound"}))
        self.assertEqual([post(b"hello", None)[0], post(b"hello", "http://evil.example")[0], post(b"hello", kind="text/plain")[0]], [403] * 3)
