import http.client
import io
import json
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from unittest import mock

from spedicus.agent import addons, speech, speech_worker
from spedicus.agent.loop import MANNERS, Agent
from spedicus.agent.server import make_server
from spedicus.agent.tools import Toolbox

# Stands in for the voices: a tone that is longer for a longer text.
FAKE_NUMPY_KOKORO = '''
class Kokoro:
    def __init__(self, model, voices): pass
    def create(self, text, voice, speed, lang):
        if text == "crash": raise SystemExit
        if text == "bad": raise ValueError("no such sound")
        import numpy as np
        print("chatter that must not end up in the sound")
        return np.sin(np.arange(int(2400 * len(text) / speed)) / 20).astype("float32") * 0.5, 24000
'''
try:
    import numpy
except ImportError:
    numpy = None


class FakeModel:
    model, context, speed = "fake", 16384, None

    def __init__(self):
        self.seen = []

    def chat(self, messages, tools, think=False, **more):
        self.seen.append(messages[0]["content"])
        yield {"content": "Hi."}

    def unload(self):
        pass

    def cancel(self):
        pass

    def on_graphics_card(self):
        return None


class SpeechTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.temp, self.model = Path(temp.name).resolve(), FakeModel()
        box = Toolbox(self.temp / "work", self.temp / "home", online=False)
        self.agent = Agent(self.model, box)
        self.server = make_server(self.agent, 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.speech = self.server.speech
        self.addCleanup(self.speech.close)

    def ask(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=60)
        self.addCleanup(conn.close)
        conn.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"})
        reply = conn.getresponse()
        return reply.status, reply.read()

    def installed(self):
        folder = self.temp / "voices"
        (folder / "kokoro_onnx").mkdir(parents=True)
        (folder / "kokoro_onnx" / "__init__.py").write_text(FAKE_NUMPY_KOKORO, encoding="utf-8")
        self.speech.folder = lambda: folder

    def test_nothing_is_installed_until_asked(self):
        with mock.patch.object(addons, "run", side_effect=AssertionError):
            state = json.loads(self.ask("GET", "/api/speech")[1])
            self.assertFalse(state["installed"] or state["installing"])
            self.assertIn(state["suggested"], [v["id"] for v in state["voices"]])
            status, reply = self.ask("POST", "/api/speech", {"message": "Hello", "voice": "sam"})
        self.assertEqual(status, 400)
        self.assertIn(b"not installed", reply)

    def test_installing_offline_says_why_not(self):
        self.ask("POST", "/api/speech", {"install": True})
        self.speech.installing.join(20)
        self.assertIn("offline", json.loads(self.ask("GET", "/api/speech")[1])["problem"])

    @unittest.skipUnless(numpy, "needs numpy")
    def test_every_voice_speaks_and_one_program_does_it_all(self):
        self.installed()
        programs = set()
        for voice in speech.VOICES:
            status, sound = self.ask("POST", "/api/speech", {"message": "Hello there", "voice": voice})
            self.assertEqual(status, 200, sound)
            with wave.open(io.BytesIO(sound)) as file:
                heard = numpy.frombuffer(file.readframes(file.getnframes()), "<i2") / 32767
                self.assertGreater(file.getnframes() / file.getframerate(), 0.8)
            self.assertLess(numpy.abs(heard).max(), 0.97)
            self.assertGreater(numpy.sqrt(numpy.mean(heard ** 2)), 0.05)
            programs.add(self.speech.process.pid)
        self.assertEqual(len(programs), 1)

    @unittest.skipUnless(numpy, "needs numpy")
    def test_it_goes_on_after_a_problem(self):
        self.installed()
        self.assertRaisesRegex(speech.SpeechError, "no such sound", self.speech.say, "bad", "sam")
        self.assertRaisesRegex(speech.SpeechError, "stopped", self.speech.say, "crash", "sam")
        self.assertTrue(self.speech.say("Hello", "sam").startswith(b"RIFF"))
        self.speech.close()
        self.assertIsNone(self.speech.process)

    def test_strange_requests_are_refused(self):
        for body in ({"message": "Hello", "voice": "nobody"}, {"message": "Hello", "voice": ["sam"]}, {"voice": "sam"}):
            self.assertEqual(self.ask("POST", "/api/speech", body)[0], 400)

    @unittest.skipUnless(numpy, "needs numpy")
    def test_a_higher_voice_is_higher(self):
        tone = numpy.sin(2 * numpy.pi * 200 * numpy.arange(24000) / 24000)
        for pitch in (0.86, 1.3):
            bent = speech_worker.bend(numpy, tone, 24000, pitch)
            strongest = numpy.fft.rfftfreq(len(bent), 1 / 24000)[numpy.abs(numpy.fft.rfft(bent)).argmax()]
            self.assertAlmostEqual(strongest, 200 * pitch, delta=3)

    def test_the_owner_chooses_how_much_personality(self):
        for sent, used in (("plain", "plain"), ("extra", "extra"), (None, "himself"), (["x"], "himself")):
            self.ask("POST", "/api/chat", {"message": "Hello", "manner": sent})
            self.assertIn(MANNERS[used], self.model.seen[-1])

    def test_the_instructions_stay_the_same_within_a_chat(self):
        for _ in range(2):
            self.ask("POST", "/api/chat", {"message": "Hello", "manner": "extra"})
        self.assertEqual(self.model.seen[0], self.model.seen[1])


if __name__ == "__main__":
    unittest.main()
