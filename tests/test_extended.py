import unittest
from scripts.extend_core import dataset, FACTS, encode
from scripts.build_curriculum import split_problems


class ExtendedTests(unittest.TestCase):
    def test_disjoint(self):
        train, dev, test = dataset()
        sets = [
            {p.key for p in group} for group in (train, dev, test, split_problems()[1])
        ]
        self.assertEqual([len(s) for s in sets], [33894, 500, 500, 256])
        self.assertEqual(len(set.union(*sets)), sum(map(len, sets)))
        self.assertEqual([p.key for p in test], [p.key for p in dataset()[2]])

    def test_labels(self):
        x, y = encode(FACTS)
        for i, (prompt, answer) in enumerate(FACTS):
            prefix = f"User: {prompt}\nAssistant:".encode()
            self.assertEqual(bytes(x[i, : len(prefix)].tolist()), prefix)
            self.assertTrue((y[i, : len(prefix) - 1] == -100).all())
            self.assertEqual(
                bytes(y[i][y[i] != -100].tolist()), f" {answer}\n".encode()
            )
