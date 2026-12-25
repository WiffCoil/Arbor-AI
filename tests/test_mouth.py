import http.client
import json
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

from spedicus.agent import addons, ear, mouth
from spedicus.agent.loop import Agent
from spedicus.agent.server import make_server
from spedicus.agent.tools import Toolbox
from tests.test_agent import FakeModel

# Stands in for the voices: the "sound" says what it was asked to say.
FAKE = """
import json, sys
print(json.dumps({"ready": True}), flush=True)
for line in sys.stdin:
    job = json.loads(line)
    open(job["file"], "w").write(job["text"] + " / " + ",".join(job["mix"]))
    print(json.dumps({"error": "hoarse"} if job["text"] == "bad" else {"lasts": 1}), flush=True)
"""


class MouthTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "é"
        self.home.mkdir()
        (self.home / "fake.py").write_text(FAKE)
        for patch in (mock.patch.object(addons, "get", side_effect=lambda home, name, *rest: self.fetched.append(name) or self.home),
                      mock.patch.object(mouth.Mouth, "worker", self.home / "fake.py")):
            patch.start()
            self.addCleanup(patch.stop)
        self.fetched = []

    def test_each_voice_speaks(self):
        him = mouth.Mouth(types.SimpleNamespace(home=self.home, online=True))
        self.addCleanup(him.close)
        self.assertIsNone(him.say(" ", "willow"))
        for name, voice in mouth.VOICES.items():
            self.assertEqual(him.say("Hi", name).decode(), "Hi / " + ",".join(voice[2]))
            self.assertAlmostEqual(sum(voice[2].values()), 1)
            self.assertEqual(len({v[0] for v in voice[2]}), 1, "British and American do not mix")
        self.assertEqual(self.fetched, ["voice"])  # It started once.
        with self.assertRaisesRegex(ear.EarError, "no voice called hal"):
            him.say("Hi", "hal")
        with self.assertRaisesRegex(ear.EarError, "hoarse"):
            him.say("bad", "willow")

    def test_the_rhythm_of_a_person(self):
        with mock.patch.object(sys, "path", [str(Path(mouth.__file__).parent), *sys.path]):
            import mouth_worker
        said = mouth_worker.sentences('Hmm... so version 3.5 is out! Did you "see" it? It costs 4.99 dollars.')
        self.assertEqual([s[0] for s in said], ["Hmm…", "so version 3.5 is out!", 'Did you "see" it?', "It costs 4.99 dollars."])
        self.assertGreater(said[0][2], said[1][2])  # A longer breath after a thought that trails off,
        self.assertGreater(said[1][1], said[0][1])  # and more speed when it is exciting.
        self.assertEqual(mouth_worker.sentences("... !"), [])
        self.assertEqual(mouth_worker.human("Hmm, the hammer. Mhm!", str.upper), "hmmm, THE HAMMER. mmˈhm!")

    def test_the_page_gets_sound_and_nobody_else(self):
        agent = Agent(mock.Mock(model="m", speed=None), Toolbox(self.home / "work", self.home / "data"))
        server = make_server(agent, 0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]

        def post(body, origin=f"http://127.0.0.1:{port}"):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
            self.addCleanup(conn.close)
            conn.request("POST", "/api/say", body, {"Content-Type": "application/json", **({"Origin": origin} if origin else {})})
            reply = conn.getresponse()
            return reply.status, reply.headers.get_content_type(), reply.read()
        self.assertEqual(post(json.dumps({"text": "", "voice": "sage"})), (200, "application/json", b"{}"))
        self.assertEqual(post(json.dumps({"text": "Hey", "voice": "sage"})), (200, "audio/wav", b"Hey / am_michael,am_fenrir"))
        self.assertEqual([post("{}")[0], post("[")[0], post(json.dumps({"text": "x", "voice": "hal"}))[0]], [400] * 3)
        self.assertEqual([post("{}", None)[0], post("{}", "http://evil.example")[0]], [403] * 2)

    def test_he_knows_when_he_is_heard(self):
        box = Toolbox(self.home / "work", self.home / "data")
        for aloud in (True, False):
            model = FakeModel([{"content": "Hey."}])
            list(Agent(model, box).ask("hi", aloud=aloud))
            self.assertEqual("spoken" in json.dumps(model.seen[0]), aloud)


if __name__ == "__main__":
    unittest.main()
