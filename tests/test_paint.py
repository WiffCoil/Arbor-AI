import hashlib
import http.server
import io
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from spedicus.agent import addons, paint
from spedicus.agent.tools import Toolbox

DATA = bytes(range(256)) * 9000


class Shop(http.server.BaseHTTPRequestHandler):
    """Hands out DATA, breaking off halfway through the first request for it."""
    asked = []

    def do_GET(self):
        wanted = self.headers.get("Range")
        self.asked.append(wanted)
        first = int(wanted[6:-1]) if wanted else 0
        self.send_response(206 if wanted else 200)
        self.send_header("Content-Length", str(len(DATA) - first))
        self.end_headers()
        self.wfile.write(DATA[first:] if wanted else DATA[:1 << 20])

    def log_message(self, *args):
        pass


class PaintTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.box = Toolbox(self.base / "work", self.base / "home")
        self.calls, self.cards = [], ["Test card"]

    def make(self, **args):
        """Use the tool with the program replaced by a stand-in."""
        base = self.base / "home" / "addons"
        for name in ("paint", "paint-model"):
            (base / name).mkdir(parents=True, exist_ok=True)

        def run(argv, stopping, timeout=600, folder=None, both=False, watched=True):
            argv = [str(a) for a in argv]
            self.calls.append(argv)
            if "--list-devices" in argv:
                return "loading\nCPU\tSome processor\n" + "".join(f"Vulkan0\t{c}\n" for c in self.cards)
            self.said = (folder / argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
            (folder / argv[argv.index("-o") + 1]).write_bytes(b"\x89PNG" + b"x" * 2000)
            return ""
        with mock.patch.object(addons, "get", lambda home, name, *_: base / name), mock.patch.object(addons, "run", run):
            return self.box.run("make_picture", args)

    def test_a_picture_is_made_and_shown(self):
        rested = []
        self.box.rest = lambda: rested.append(True)
        worked, text = self.make(prompt="A café on the moon,\nphoto", shape="tall", file_name="moon.png")
        self.assertTrue(worked, text)
        self.assertEqual(self.box.made, [self.box.folder / "moon.png"])
        self.assertTrue((self.box.folder / "moon.png").is_file())
        self.assertEqual(self.said, "A café on the moon, photo")
        self.assertTrue(rested)  # The chat model made room.
        command = self.calls[-1]
        self.assertEqual(command[command.index("-W") + 1:command.index("-W") + 4], ["768", "-H", "1344"])
        self.assertIn("--disable-image-metadata", command)
        self.assertFalse(list((self.base / "home" / "addons").glob("new-*")))
        worked, text = self.make(prompt="A café on the moon", file_name="moon")  # Never over an older one.
        self.assertTrue((self.box.folder / "moon (2).png").exists(), text)

    def test_a_picture_is_made_to_move(self):
        base, said = self.base / "home" / "addons", []
        (base / "paint").mkdir(parents=True)
        first = self.base / "first.png"
        first.write_bytes(b"first")

        def run(argv, stopping, timeout=600, folder=None, both=False, watched=True):
            argv = [str(a) for a in argv]
            if "--list-devices" in argv:
                return "CPU\tSome processor\n" + "".join(f"Vulkan0\t{c}\n" for c in self.cards)
            said.append(argv)
            self.assertEqual((folder / argv[argv.index("-i") + 1]).read_bytes(), b"first")
            (folder / argv[argv.index("-o") + 1]).write_bytes(b"x" * 2000)
            return ""
        with mock.patch.object(addons, "get", lambda home, name, *_: base / name), mock.patch.object(addons, "run", run):
            for cards, seconds, frames in ((["Card"], 4, "69"), (["Card"], 9, "81"), ([], 4, "49"), ([], 1, "33")):
                self.cards = cards
                clip, work, useful, card = paint.move(self.box, first, "A man jumps.", seconds)
                self.assertEqual((clip.name, clip.parent, card), ("clip.avi", work, bool(cards)))
                self.assertEqual(said[-1][said[-1].index("--video-frames") + 1], frames)
                self.assertEqual(useful, (int(frames) - paint.SETTLES) / paint.PACE)
            with self.assertRaises(paint.PaintError):
                paint.move(self.box, first, "a naked child", 3)

    def test_without_a_graphics_card_it_is_smaller_and_says_so(self):
        self.cards = []
        worked, text = self.make(prompt="A red fox in the snow")
        self.assertTrue(worked, text)
        self.assertIn("no graphics card", text)
        self.assertIn("512", self.calls[-1])
        self.assertEqual(self.box.made[0].name, "A red fox in the snow.png")

    def test_what_it_refuses(self):
        for args in ({"prompt": " "}, {"prompt": "A cat", "shape": "round"}, {"prompt": "a nude 12 year old"}):
            worked, text = self.make(**args)
            self.assertFalse(worked, text)
        self.assertFalse(self.calls)
        self.assertTrue(self.make(prompt="A nude statue in a museum")[0])
        self.assertTrue(self.make(prompt="Children flying kites")[0])

    def test_a_broken_download_carries_on(self):
        Shop.asked = []
        shop = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Shop)
        threading.Thread(target=shop.serve_forever, daemon=True).start()
        self.addCleanup(shop.server_close)
        self.addCleanup(shop.shutdown)
        address, good = f"http://127.0.0.1:{shop.server_address[1]}/", hashlib.sha256(DATA).hexdigest()
        news, stop = [], threading.Event()
        wanted = {"about": "test model", "packages": [], "files": {}, "large": [("a.bin", address, good, len(DATA))]}
        with mock.patch.dict(addons.ADDONS, {"test": wanted}), mock.patch.object(stop, "wait", lambda s: None):
            folder = addons.get(self.base, "test", stop, tell=news.append)
            self.assertEqual((folder / "a.bin").read_bytes(), DATA)
            self.assertEqual(Shop.asked, [None, f"bytes={1 << 20}-"])
            self.assertEqual(addons.get(self.base, "test", stop, online=False), folder)
            wanted["large"] = [("a.bin", address, "0" * 64, len(DATA))]
            with self.assertRaisesRegex(addons.AddonError, "thrown away"):
                addons.get(self.base, "test", stop)
            wanted["large"] = [("a.bin", address, good, 10 ** 18)]
            with self.assertRaisesRegex(addons.AddonError, "free disk space"):
                addons.get(self.base, "test", stop)

    def test_a_program_comes_as_a_zip(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as file:
            file.writestr("tool", "hello")
        (self.base / "tool.zip").write_bytes(packed.getvalue())
        wanted = {"about": "test tool", "packages": [], "files": {},
                  "zip": ((self.base / "tool.zip").as_uri(), hashlib.sha256(packed.getvalue()).hexdigest())}
        with mock.patch.dict(addons.ADDONS, {"test": wanted}):
            self.assertEqual((addons.get(self.base, "test", threading.Event()) / "tool").read_text(), "hello")
            wanted["zip"] = ()
            with self.assertRaisesRegex(addons.AddonError, "no test tool for this kind"):
                addons.get(self.base, "test", threading.Event())

    @unittest.skipUnless(sys.platform in ("win32", "linux"), "no program for this computer")
    def test_the_real_program_starts(self):
        program = addons.get(self.base, "paint", threading.Event())
        self.assertIsInstance(paint.devices(program, threading.Event()), list)


if __name__ == "__main__":
    unittest.main()
