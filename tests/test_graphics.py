import json
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from spedicus.agent import graphics, hardware
from spedicus.agent.graphics import BIG, HUGE, SMALL, TINY, Graphics
from spedicus.agent.guests import Desk
from spedicus.agent.llm import Ollama

GB = 2 ** 30
CARD = {"name": "NVIDIA GeForce RTX 4070 Ti", "brand": "NVIDIA", "memory": 12, "free": 11, "heat": 40, "driver": "566.14"}


def tool(out="", code=0, err=""):
    return subprocess.CompletedProcess([], code, out, err)


class FakeOllama:
    keep = context = until = 0
    layers, speed, takes = None, 0, {TINY: 3.2, SMALL: 4.4, BIG: 7.6, HUGE: 19}

    def __init__(self, *has, version="0.40.0"):
        self.model, self.has, self.held, self.pulled, self.said = SMALL, set(has), {}, [], version

    def installed(self, model=None):
        return (model or self.model) in self.has

    def loaded(self):
        return dict(self.held)

    def unload(self, model=None):
        self.held.pop(model or self.model, None)

    def chat(self, messages, tools, **more):
        size = int(self.takes.get(self.model, 1) * GB)
        self.held[self.model] = size, 0 if self.layers == 0 else size  # The copy for questions sees the same.
        self.speed = 80
        return iter([{"content": "1 2 3"}])

    def version(self):
        return self.said

    def pull(self, model=None):
        self.pulled.append(model)
        self.has.add(model)
        yield {"total": 10, "completed": 10}


class FindTests(unittest.TestCase):
    def ask(self, result):
        with mock.patch.object(hardware, "_nvidia_tools", return_value=["nvidia-smi"]), \
                mock.patch("subprocess.run", side_effect=[result]):
            return hardware.nvidia()

    def test_reads_the_tool_of_nvidia(self):
        found, trouble = self.ask(tool("NVIDIA GeForce RTX 4070 Ti, 12282, 10900, 41, 566.14\n"))
        self.assertEqual((found[0]["name"], round(found[0]["memory"]), found[0]["driver"], trouble), (CARD["name"], 12, "566.14", ""))

    def test_a_card_that_does_not_tell_its_memory_is_still_a_card(self):
        asked = self.ask(tool("NVIDIA GeForce RTX 4070 Ti, [N/A], [N/A], [N/A], 566.14\n"))
        with mock.patch.object(hardware, "WINDOWS", True), mock.patch.object(hardware, "nvidia", return_value=asked), \
                mock.patch.object(hardware, "registered", return_value=[dict(CARD, free=None)]):
            found, _ = hardware.cards()
        self.assertEqual([(c["name"], c["memory"], c["free"]) for c in found], [(CARD["name"], 12, None)])

    def test_nothing_that_the_tool_does_stops_the_start(self):
        for result, text in ((subprocess.TimeoutExpired("x", 1), "did not answer"), (OSError("no"), "did not start"),
                             (tool("NVIDIA-SMI has failed", 9), "has failed"), (tool(""), "found no card")):
            found, trouble = self.ask(result)
            self.assertEqual(found, [])
            self.assertIn(text, trouble)
        with mock.patch.object(hardware, "_nvidia_tools", return_value=[]):
            self.assertEqual(hardware.nvidia(), ([], ""))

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
            if name == hardware.ADAPTERS:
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
            found = hardware.registered()
        self.assertEqual([(c["brand"], c["memory"], c["driver"]) for c in found], [("NVIDIA", 12, "566.14"), ("AMD", 24, "")])


    def test_reads_other_computers(self):
        with tempfile.TemporaryDirectory() as temp:
            card = Path(temp) / "card0/device"
            (card / "hwmon/hwmon3").mkdir(parents=True)
            for name, text in (("vendor", "0x1002\n"), ("mem_info_vram_total", str(16 * GB)), ("mem_info_vram_used", str(2 * GB)),
                               ("hwmon/hwmon3/temp1_input", "61000")):
                (card / name).write_text(text)
            (Path(temp) / "card1/device").mkdir(parents=True)
            (Path(temp) / "card1/device/vendor").write_text("0x8086")
            with mock.patch.object(sys, "platform", "linux"):
                self.assertEqual([(c["name"], c["memory"], c["free"], c["heat"]) for c in hardware.elsewhere(Path(temp))],
                                 [("AMD graphics", 16, 14, 61)])
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(hardware, "ram", return_value=24):
            self.assertEqual(hardware.elsewhere()[0]["memory"], 16)

    def test_this_computer_answers(self):
        self.assertGreater(hardware.ram(), 0.5)
        if hardware.WINDOWS:  # Whether Windows understands the question. A computer without a card says 0 or nothing.
            used = hardware.used_on_windows(60)
            self.assertTrue(used is None or 0 <= used < 1000)


class UseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home, self.desk = Path(temp.name), Desk()
        self.now = dict(CARD)
        for patch in (mock.patch.object(hardware, "nvidia", side_effect=lambda *_: ([dict(self.now)], "")),
                      mock.patch.dict("os.environ", {"LOCALAPPDATA": str(self.home / "local")})):
            patch.start()
            self.addCleanup(patch.stop)
        for name in graphics.HIDERS:
            graphics.os.environ.pop(name, None)

    def make(self, llm, card=CARD, **more):
        with mock.patch.object(hardware, "cards", return_value=([dict(card)] if card else [], "")):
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
            if llm.model == BIG and not g.doing and not self.desk.lock.locked():
                break
            time.sleep(0.02)
        self.settle()
        self.assertEqual((g.level, llm.model, llm.keep, llm.pulled), ("normal", BIG, 15, [BIG]))
        self.assertEqual(self.make(llm).level, "normal")  # It is remembered.

    def test_a_small_card_never_gets_the_big_model(self):
        llm = FakeOllama(SMALL, BIG)
        self.make(llm, dict(CARD, memory=8)).set("all", self.desk)
        self.settle()
        self.assertEqual((llm.model, llm.context, llm.keep), (SMALL, 32768, 60))

    def settle(self):
        for _ in range(200):
            if not self.desk.lock.locked():
                return
            time.sleep(0.01)

    def test_every_card_keeps_room_for_others(self):
        for memory, light, everything in ((4, SMALL, SMALL), (6, SMALL, SMALL), (8, SMALL, SMALL), (12, SMALL, BIG), (16, SMALL, BIG), (24, SMALL, HUGE)):
            g = self.make(FakeOllama(), dict(CARD, name=f"Card {memory}", memory=memory))
            for level, model in (("light", light), ("all", everything)):
                name, context, card = g.wanted(level)
                self.assertEqual((name, card), (model, memory > 4), memory)
                if card:
                    self.assertLessEqual(g.needs(name, context), g.most())
            self.assertLessEqual(g.most(), memory - 1)

    def test_a_game_goes_first(self):
        llm = FakeOllama(SMALL, BIG)
        g = self.make(llm)
        g.level = "normal"
        g.choose()
        self.assertEqual((llm.model, llm.layers), (BIG, None))
        self.now["free"] = 6
        g.choose()
        self.assertEqual((llm.model, llm.layers), (SMALL, None))
        self.assertIn("smaller model for now", g.note)
        self.now["free"] = 2
        g.choose()
        self.assertIn("a game", g.note)
        self.assertEqual((llm.model, llm.layers), (SMALL, 0))  # It leaves the card alone.
        llm.held[SMALL] = 4 * GB, 4 * GB  # What it holds itself counts as free.
        g.choose()
        self.assertEqual((llm.model, llm.layers), (SMALL, None))
        self.now["free"] = 11
        g.choose()
        self.assertEqual((llm.model, g.note, llm.held), (BIG, "", {}))

    def test_meets_a_card_once(self):
        llm = FakeOllama(SMALL, BIG)
        g = self.make(llm)
        g.warm, said = lambda: list(llm.chat([], [])), []
        with mock.patch.object(hardware, "cards", return_value=([dict(CARD)], "")):
            g.meet(said.append)
        self.assertEqual(g.known, {f"{SMALL} 16384": {"gb": 4.4, "whole": True, "speed": 80, "heat": 40}})
        self.assertTrue(any(CARD["name"] in text for text in said))
        state = g.status()
        self.assertEqual((state["checked"], state["seen"], state["gauge"]["most"], state["choices"][0]["gb"]), (True, False, 10.5, 4.4))
        self.assertTrue(self.make(llm).known)
        self.assertFalse(self.make(llm, dict(CARD, name="Another")).known)
        g.set("normal", self.desk)  # A choice that is new is measured at once.
        self.settle()
        self.assertEqual((g.known[f"{BIG} 16384"]["gb"], len(g.known)), (7.6, 2))

    def test_goes_a_step_down_if_it_does_not_fit(self):
        llm = FakeOllama(SMALL, TINY)
        llm.takes = {**llm.takes, SMALL: 5.5}  # More than was thought, and more than this card may give.
        card = dict(CARD, name="Small", memory=6, free=5.8)
        self.now = dict(card)
        g = self.make(llm, card)
        g.warm = lambda: list(llm.chat([], []))
        with mock.patch.object(hardware, "cards", return_value=([card], "")):
            g.meet()
        self.assertEqual((llm.model, g.known[f"{SMALL} 16384"]["whole"], g.known[f"{TINY} 16384"]["whole"]), (TINY, False, True))
        llm.has.discard(TINY)
        g.choose()
        self.assertEqual((llm.model, llm.layers), (SMALL, 0))

    def test_a_card_that_ollama_does_not_use_is_not_called_too_small(self):
        llm = FakeOllama(SMALL)
        g = self.make(llm)
        g.warm = lambda: llm.held.update({SMALL: (4 * GB, 0)})
        llm.chat = lambda *a, **k: iter(())
        with mock.patch.object(hardware, "cards", return_value=([dict(CARD)], "")):
            g.meet()
        self.assertEqual((list(g.known), g.wanted()), (["processor"], (SMALL, 16384, True)))

    def test_pictures_keep_to_the_limit_and_wait_for_a_hot_card(self):
        g, said = self.make(FakeOllama()), []
        stopping = mock.Mock(is_set=lambda: False, wait=lambda _: self.now.update(heat=self.now["heat"] - 4))
        self.now["heat"] = 86
        self.assertEqual(g.for_pictures(stopping, said.append), 10.5)
        self.assertEqual((len(said), self.now["heat"]), (3, 74))
        self.now["free"] = 5
        self.assertEqual(g.for_pictures(stopping, said.append), 4.5)
        self.now["free"] = 2
        self.assertEqual(g.for_pictures(stopping, said.append), 0)
        self.assertIsNone(self.make(FakeOllama(), None).for_pictures(stopping, said.append))

    def test_what_the_owner_started_it_with_goes_first(self):
        llm = FakeOllama("mine")
        self.make(llm, model="mine", context=9000).set("all", self.desk)
        self.settle()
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
        llm.context = 16384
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
