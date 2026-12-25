import json
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from spedicus.agent import graphics
from spedicus.agent.graphics import BIG, SMALL, Graphics
from spedicus.agent.guests import Desk
from spedicus.agent.llm import Ollama

GB = 2 ** 30
CARD = {"name": "NVIDIA GeForce RTX 4070 Ti", "brand": "NVIDIA", "memory": 12, "free": 10, "driver": "566.14"}


def tool(out="", code=0, err=""):
    return subprocess.CompletedProcess([], code, out, err)


class FakeOllama:
    keep = context = until = 0

    def __init__(self, *has, version="0.40.0"):
        self.model, self.has, self.held, self.pulled, self.said = SMALL, set(has), {}, [], version

    def installed(self, model=None):
        return (model or self.model) in self.has

    def loaded(self):
        return dict(self.held)

    def unload(self, model=None):
        self.held.pop(model or self.model, None)

    def version(self):
        return self.said

    def pull(self, model=None):
        self.pulled.append(model)
        self.has.add(model)
        yield {"total": 10, "completed": 10}


class FindTests(unittest.TestCase):
    def ask(self, result):
        with mock.patch.object(graphics, "_nvidia_tools", return_value=["nvidia-smi"]), \
                mock.patch("subprocess.run", side_effect=[result]):
            return graphics.nvidia()

    def test_reads_the_tool_of_nvidia(self):
        found, trouble = self.ask(tool("NVIDIA GeForce RTX 4070 Ti, 12282, 10900, 566.14\n"))
        self.assertEqual((found[0]["name"], round(found[0]["memory"]), found[0]["driver"], trouble), (CARD["name"], 12, "566.14", ""))

    def test_a_card_that_does_not_tell_its_memory_is_still_a_card(self):
        with mock.patch.object(graphics, "nvidia", return_value=self.ask(tool("NVIDIA GeForce RTX 4070 Ti, [N/A], [N/A], 566.14\n"))), \
                mock.patch.object(graphics, "registered", return_value=[dict(CARD, free=None)]):
            found, _ = graphics.cards()
        self.assertEqual([(c["name"], c["memory"], c["free"]) for c in found], [(CARD["name"], 12, None)])

    def test_nothing_that_the_tool_does_stops_the_start(self):
        for result, text in ((subprocess.TimeoutExpired("x", 1), "did not answer"), (OSError("no"), "did not start"),
                             (tool("NVIDIA-SMI has failed", 9), "has failed"), (tool(""), "found no card")):
            found, trouble = self.ask(result)
            self.assertEqual(found, [])
            self.assertIn(text, trouble)
        with mock.patch.object(graphics, "_nvidia_tools", return_value=[]):
            self.assertEqual(graphics.nvidia(), ([], ""))

    def test_reads_the_settings_of_windows(self):
        keys = {"0000": {"MatchingDeviceId": r"PCI\VEN_10DE&DEV_2782", "DriverDesc": "GeForce", "DriverVersion": "32.0.15.6614",
                         "HardwareInformation.qwMemorySize": 12 * GB},
                "0001": {"MatchingDeviceId": r"pci\ven_1002&dev_744c", "DriverDesc": "Radeon",
                         "HardwareInformation.qwMemorySize": (24 * GB).to_bytes(8, "little")},
                "0002": {"MatchingDeviceId": "root\\virtual", "DriverDesc": "Remote screen"}}

        class Key:
            def __init__(self, values):
                self.values = values

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

        def open_key(_, name):
            if name == graphics.ADAPTERS:
                return Key({})
            if name not in keys:
                raise OSError
            return Key(keys[name])

        def query(key, name):
            if name not in key.values:
                raise OSError
            return key.values[name], 0
        fake = types.SimpleNamespace(HKEY_LOCAL_MACHINE=0, OpenKey=open_key, QueryValueEx=query)
        with mock.patch.dict(sys.modules, winreg=fake):
            found = graphics.registered()
        self.assertEqual([(c["brand"], c["memory"], c["driver"]) for c in found], [("NVIDIA", 12, "566.14"), ("AMD", 24, "")])


class UseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home, self.desk = Path(temp.name), Desk()
        self.now = dict(CARD)
        for patch in (mock.patch.object(graphics, "nvidia", side_effect=lambda *_: ([dict(self.now)], "")),
                      mock.patch.dict("os.environ", {"LOCALAPPDATA": str(self.home / "local")})):
            patch.start()
            self.addCleanup(patch.stop)
        for name in graphics.HIDERS:
            graphics.os.environ.pop(name, None)

    def make(self, llm, card=CARD, **more):
        with mock.patch.object(graphics, "cards", return_value=([dict(card)] if card else [], "")):
            return Graphics(llm, self.home, **more)

    def test_light_by_default_and_the_big_model_only_when_chosen(self):
        llm = FakeOllama(SMALL)
        g = self.make(llm)
        g.choose()
        self.assertEqual((llm.model, llm.context, llm.keep), (SMALL, 16384, 5))
        self.assertEqual(g.set("normal", self.desk), 6.6)  # Asks first.
        self.assertEqual((g.level, llm.pulled), ("light", []))
        g.set("normal", self.desk, download=True)
        for _ in range(100):
            if g.level == "normal" and not g.doing:
                break
            time.sleep(0.02)
        self.assertEqual((g.level, llm.model, llm.keep, llm.pulled), ("normal", BIG, 15, [BIG]))
        self.assertEqual(self.make(llm).level, "normal")  # It is remembered.

    def test_a_small_card_never_gets_the_big_model(self):
        llm = FakeOllama(SMALL, BIG)
        self.make(llm, dict(CARD, memory=8)).set("all", self.desk)
        self.assertEqual((llm.model, llm.context, llm.keep), (SMALL, 32768, 60))

    def test_a_game_goes_first(self):
        llm = FakeOllama(SMALL, BIG)
        g = self.make(llm)
        g.set("normal", self.desk)
        self.assertEqual(llm.model, BIG)
        self.now["free"] = 6
        g.choose()
        self.assertEqual(llm.model, SMALL)
        self.assertIn("small model for now", g.note)
        self.now["free"] = 2
        g.choose()
        self.assertIn("a game", g.note)
        llm.held[SMALL] = 4 * GB, 4 * GB  # What it holds itself counts as free.
        g.choose()
        self.assertEqual((llm.model, "leave only" in g.note), (SMALL, False))
        self.now["free"] = 11
        g.choose()
        self.assertEqual((llm.model, g.note, llm.held), (BIG, "", {}))

    def test_what_the_owner_started_it_with_goes_first(self):
        llm = FakeOllama("mine")
        self.make(llm, model="mine", context=9000).set("all", self.desk)
        self.assertEqual((llm.model, llm.context, llm.keep), ("mine", 9000, 60))

    def test_free(self):
        llm = FakeOllama(SMALL)
        llm.held = {SMALL: (1, 1), "of another program": (1, 1)}
        g = self.make(llm)
        g.free(self.desk)
        self.assertEqual(list(g.own.held), ["of another program"])
        self.desk.take()
        self.assertRaises(ValueError, g.free, self.desk)

    def said(self, card=CARD, held=(4 * GB, 0), log="", version="0.40.0"):
        (self.home / "ollama.log").write_text(log)
        llm = FakeOllama(SMALL, version=version)
        llm.held = {SMALL: held}
        return " ".join(self.make(llm, card).status()["text"])

    def test_says_what_it_does_and_why(self):
        cpu = 'msg="inference compute" id=cpu library=cpu name=cpu description=cpu libdirs=ollama\n'
        amd = dict(CARD, name="Radeon", brand="AMD", driver="32.0.1.1")
        for expected, text in (
                ("thinks on NVIDIA GeForce RTX 4070 Ti and uses at least 4.0 GB", self.said(held=(4 * GB, 4 * GB))),
                ("found no graphics card", self.said(None)),
                ("driver of the card is too old", self.said(dict(CARD, driver="537.10"))),
                ("Ollama 0.24.1 is too old", self.said(amd, version="0.24.1")),
                ("saw no card when it started", self.said(log=cpu)),
                ("built into the processor", self.said(dict(amd, brand="Intel"), log=cpu)),
                ("Only 50% of the model", self.said(held=(4 * GB, 2 * GB), log=cpu)),
                ("too small for this model", self.said(dict(CARD, memory=4), held=(5 * GB, 3 * GB)))):
            self.assertIn(expected, text)
        with mock.patch.dict("os.environ", CUDA_VISIBLE_DEVICES="-1"):
            self.assertIn("hides the card from Ollama: CUDA_VISIBLE_DEVICES", self.said())
        self.assertIn("not using it now", " ".join(self.make(FakeOllama()).status()["text"]))

    def test_reads_the_last_start_in_the_notes_of_ollama(self):
        (self.home / "ollama.log").write_text(
            'msg="discovering available GPUs..."\nmsg="inference compute" id=cpu library=cpu description=cpu\n'
            'msg="discovering available GPUs..."\nlevel=WARN msg="NVIDIA driver too old" driver=537\n'
            'msg="inference compute" id=0 library=CUDA description="NVIDIA GeForce RTX 4070 Ti" libdirs=cuda_v13\n')
        names, warnings = graphics.ollama_saw(self.home)
        self.assertEqual((names, len(warnings)), ([CARD["name"]], 1))


class AskTests(unittest.TestCase):
    def test_looks_at_the_card_only_before_a_model_is_loaded(self):
        llm, looked, sent = Ollama("m"), [], []
        llm.before = lambda: looked.append(1)

        def stream(method, path, body=None, timeout=None):
            sent.append(body)
            yield {"done": True}
        with mock.patch.object(llm, "_stream", stream):
            list(llm.chat([], [])), list(llm.chat([], []))
            self.assertEqual((len(looked), sent[0]["keep_alive"]), (1, "5m"))
            llm.unload()
            list(llm.chat([], []))
        self.assertEqual(len(looked), 2)


if __name__ == "__main__":
    unittest.main()
