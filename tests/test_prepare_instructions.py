from pathlib import Path
import json
import tempfile
import unittest
from scripts.prepare_instructions import prepare


class PrepareTests(unittest.TestCase):
    def test_train_only_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            t = Path(temp)
            a, b, output = t/"train.txt", t/"val.txt", t/"train.jsonl"
            a.write_text("User: A\nAssistant: alpha\n\n")
            b.write_text("User: B\nAssistant: beta\n\n")
            self.assertEqual(prepare(a, b, output), 1)
            self.assertEqual(json.loads(output.read_text()), {"prompt":"A","response":"alpha"})
            with self.assertRaises(FileExistsError):
                prepare(a,b,output)

    def test_prevents_overlap(self):
        with tempfile.TemporaryDirectory() as temp:
            t = Path(temp)
            a, b, output = t/"train.txt", t/"val.txt", t/"train.jsonl"
            a.write_text("User: A\nAssistant: alpha\n")
            b.write_text("User: A\nAssistant: alternate\n")
            with self.assertRaisesRegex(ValueError,"overlap"):
                prepare(a,b,output)
            self.assertFalse(output.exists())
