"""CPU regression tests for bounded unattended training, recovery, and guardrails."""
from argparse import Namespace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import torch
from spedicus.checkpoint import load_checkpoint
from scripts.autotrain import Guard, GracefulStop, validation_starts

ROOT = Path(__file__).resolve().parents[1]


class AutoTrainTests(unittest.TestCase):
    def test_validation_offsets_are_fixed_and_bounded(self):
        self.assertEqual(validation_starts(100, 16, 4), [0, 27, 55, 83])
        self.assertEqual(validation_starts(17, 16, 4), [0])

    def test_stop_and_temperature_fail_closed(self):
        args = Namespace(max_hours=1, max_temp=75)
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            guard = Guard(args, "cpu", directory)
            (directory / "STOP").write_text("stop")
            with self.assertRaises(GracefulStop):
                guard.check()
            (directory / "STOP").unlink()
            gpu = Guard(args, "cuda", directory)
            gpu.smi = None
            with self.assertRaisesRegex(GracefulStop, "telemetry unavailable"):
                gpu.check(force_poll=True)
            gpu.smi = "mock-nvidia-smi"
            result = subprocess.CompletedProcess([], 0, stdout="76\n", stderr="")
            with patch("scripts.autotrain.subprocess.run", return_value=result):
                with self.assertRaisesRegex(GracefulStop, "at or above"):
                    gpu.check(force_poll=True)

    def test_train_resume_and_refuse_changed_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            local = Path(temporary)
            train, val, out = local / "train.txt", local / "val.txt", local / "run"
            train.write_text("Training examples use letters and numbers.\n" * 30)
            val.write_text("Evaluation text is held apart from training.\n" * 12)
            command = [sys.executable, str(ROOT / "scripts/autotrain.py"), "--profile", "cpu-smoke",
                       "--data", str(train), "--validation", str(val), "--run-dir", str(out),
                       "--eval-every", "2", "--save-every", "2", "--eval-windows", "2",
                       "--step-rest", "0", "--max-hours", "0.03"]
            def invoke(*extra):
                return subprocess.run(command + list(extra), cwd=ROOT, capture_output=True,
                                      text=True, timeout=60)

            first = invoke("--max-steps", "2")
            self.assertEqual(first.returncode, 0, first.stderr + first.stdout)
            saved = torch.load(out / "latest.pt", weights_only=True, map_location="cpu")
            self.assertEqual(saved["step"], 2)
            self.assertIn("optimizer_state", saved)
            self.assertIn("train_rng", saved)
            self.assertFalse((out / ".training.lock").exists())

            # A crash may leave best.pt absent; authoritative latest can recreate it.
            (out / "best.pt").unlink()
            resumed = invoke("--resume", "--max-steps", "4")
            self.assertEqual(resumed.returncode, 0, resumed.stderr + resumed.stdout)
            self.assertIn("Resumed run at optimizer step 2", resumed.stdout)
            saved = torch.load(out / "latest.pt", weights_only=True, map_location="cpu")
            self.assertEqual(saved["step"], 4)
            self.assertEqual(load_checkpoint(out / "best.pt").config.block_size, 64)
            records = [json.loads(line) for line in (out / "metrics.jsonl").read_text().splitlines()]
            self.assertEqual([record["step"] for record in records], [0, 2, 4])
            self.assertEqual(saved["best_loss"], min(record["val_loss"] for record in records))

            train.write_text("Changed training data! " * 60)
            refused = invoke("--resume", "--max-steps", "6")
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("Corpus or training settings changed", refused.stderr)
            self.assertEqual(torch.load(out / "latest.pt", weights_only=True)["step"], 4)


if __name__ == "__main__":
    unittest.main()
