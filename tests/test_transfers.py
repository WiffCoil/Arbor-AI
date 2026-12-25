import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from spedicus.agent import addons, transfers
from spedicus.agent.transfers import Transfer


class TransferTests(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(transfers, "_all", [])
        patch.start()
        self.addCleanup(patch.stop)

    def test_tells_how_far_how_fast_and_how_long(self):
        with mock.patch.object(transfers.time, "monotonic", side_effect=[0, 2]):
            with Transfer("Picture model", "model.gguf", 1000) as it:
                it.at(200)
                seen, = transfers.view()
        self.assertEqual([seen[k] for k in ("title", "file", "have", "total", "speed", "left", "state")],
                         ["Picture model", "model.gguf", 200, 1000, 100, 8, "running"])

    def test_what_was_there_already_is_not_speed(self):
        with mock.patch.object(transfers.time, "monotonic", side_effect=[0, 10]):
            with Transfer("Picture model", total=1000, have=900) as it:
                it.at(910)
                self.assertEqual(transfers.view()[0]["speed"], 1)

    def test_says_how_it_ended(self):
        with Transfer("good", total=5):
            pass
        for title, problem in ("bad", "No internet."), ("ended", "Stopped by the user. What has arrived is kept."):
            with self.assertRaises(OSError), Transfer(title, total=5):
                raise OSError(problem)
        self.assertEqual([(t["title"], t["state"], t["problem"], t["have"]) for t in transfers.view()],
                         [("ended", "stopped", "", 0), ("bad", "failed", "No internet.", 0), ("good", "done", "", 5)])

    def test_forgets_old_ones_but_none_that_is_running(self):
        with Transfer("running"):
            for number in range(transfers.KEEP + 10):
                with Transfer(str(number)):
                    pass
            seen = transfers.view()
        self.assertEqual((len(seen), seen[0]["title"], seen[-1]["title"]), (transfers.KEEP, str(transfers.KEEP + 9), "running"))
        self.assertEqual(len({t["id"] for t in seen}), len(seen))


class ProgramTests(unittest.TestCase):
    def test_what_a_stopped_program_started_ends_too(self):
        """A film that was stopped left its browsers drawing, for as long as the PC was on."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            sign, stopping = Path(temp) / "sign.txt", threading.Event()
            child = f"import time\nwhile True:\n    open({str(sign)!r}, 'a').write('.')\n    time.sleep(.02)"
            parent = f"import subprocess, sys\nsubprocess.Popen([sys.executable, '-c', {child!r}]).wait()"

            def stop():
                while not sign.exists():
                    time.sleep(.02)
                stopping.set()
            threading.Thread(target=stop, daemon=True).start()
            with self.assertRaisesRegex(addons.AddonError, "Stopped by the user"):
                addons.run([sys.executable, "-c", parent], stopping, 30)
            size = sign.stat().st_size
            time.sleep(.4)
            self.assertEqual(sign.stat().st_size, size)
        self.assertFalse(addons.running)


if __name__ == "__main__":
    unittest.main()
