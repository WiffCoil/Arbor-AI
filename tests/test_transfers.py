import unittest
from unittest import mock

from spedicus.agent import transfers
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


if __name__ == "__main__":
    unittest.main()
