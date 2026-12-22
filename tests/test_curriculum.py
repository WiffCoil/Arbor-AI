"""Dependency-free tests for the reproducible offline curriculum."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from scripts.build_curriculum import (
    MAX_PROBLEMS,
    OPERATIONS,
    SELF_KNOWLEDGE,
    Problem,
    build,
    split_problems,
)


class CurriculumTests(unittest.TestCase):
    def test_exact_ground_truth_and_canonical_keys(self):
        self.assertEqual(Problem("add", 4, 7).answer, "11")
        self.assertEqual(Problem("add", 4, 7).key, Problem("add", 7, 4).key)
        self.assertEqual(Problem("subtract", 4, 7).answer, "-3")
        self.assertNotEqual(Problem("subtract", 4, 7).key, Problem("subtract", 7, 4).key)
        self.assertEqual(Problem("multiply", 9, 6).answer, "54")
        self.assertEqual(Problem("greater", 4, 4).answer, "No.")
        self.assertEqual(Problem("greater", 5, 4).answer, "Yes.")
        self.assertEqual(Problem("both_even", 4, 6).answer, "Yes.")
        self.assertEqual(Problem("both_even", 4, 5).answer, "No.")

    def test_disjoint_balanced_split(self):
        training, validation = split_problems(103, 52, 42)
        self.assertEqual(len(training), 103)
        self.assertEqual(len(validation), 52)
        train_keys = {p.key for p in training}
        val_keys = {p.key for p in validation}
        self.assertEqual(len(train_keys), len(training))
        self.assertEqual(len(val_keys), len(validation))
        self.assertFalse(train_keys & val_keys)
        self.assertFalse({p.prompt for p in training} & {p.prompt for p in validation})
        self.assertEqual({p.operation for p in training}, set(OPERATIONS))
        self.assertEqual({p.operation for p in validation}, set(OPERATIONS))
        self.assertEqual((training, validation), split_problems(103, 52, 42))
        self.assertNotEqual((training, validation), split_problems(103, 52, 43))

    def test_output_and_manifest_reproducible(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first"
            second = Path(directory) / "second"
            result = build(first, seed=7, train_count=100, validation_count=25)
            build(second, seed=7, train_count=100, validation_count=25)
            for name in ("train.txt", "validation.txt", "manifest.json"):
                self.assertEqual((first / name).read_bytes(), (second / name).read_bytes())
            self.assertEqual(json.loads((first / "manifest.json").read_text()), result)
            for name, split in result["splits"].items():
                data = (first / name).read_bytes()
                self.assertEqual(sha256(data).hexdigest(), split["sha256"])
                self.assertEqual(len(data), split["bytes"])
                self.assertEqual(data.count(b"User: "), split["examples"])
            train = (first / "train.txt").read_text(encoding="utf-8")
            validation = (first / "validation.txt").read_text(encoding="utf-8")
            for prompt, answer in SELF_KNOWLEDGE:
                self.assertIn(f"User: {prompt}\nAssistant: {answer}\n", train)
                self.assertNotIn(prompt, validation)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            (output / "train.txt").write_text("user data", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                build(output, train_count=10, validation_count=10)
            self.assertEqual((output / "train.txt").read_text(), "user data")
            self.assertFalse((output / "validation.txt").exists())
            self.assertFalse((output / "manifest.json").exists())

    def test_enforces_count_bounds(self):
        with self.assertRaises(ValueError):
            split_problems(0, 10)
        with self.assertRaises(ValueError):
            split_problems(MAX_PROBLEMS, 10)


if __name__ == "__main__":
    unittest.main()
