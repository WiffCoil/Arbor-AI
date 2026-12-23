import re
import unittest
from collections import Counter

from spedicus.basics import solve
from scripts.train_factors import factor_rows


class FactorTests(unittest.TestCase):
    def test_lists(self):
        self.assertEqual(solve("Factors of 1"), "1")
        self.assertEqual(
            solve("What are the factors of 36?"), "1, 2, 3, 4, 6, 9, 12, 18, 36"
        )
        self.assertEqual(solve("Factor pairs of 16"), "1 × 16, 2 × 8, 4 × 4")
        self.assertEqual(solve("Common factors of 12 and 18"), "1, 2, 3, 6")
        self.assertEqual(solve("Greatest common factor of 12 and 18"), "6")
        self.assertEqual(solve("Least common multiple of 12 and 18"), "36")
        self.assertIn("positive", solve("Factors of 0"))

    def test_split(self):
        seen = set()
        for group in factor_rows():
            labels = Counter()
            targets = set()
            for i, (q, a) in enumerate(group):
                d, n = map(
                    int, re.findall(r"\d+", q)[::-1] if i % 2 else re.findall(r"\d+", q)
                )
                labels[d, a] += 1
                targets.add(n)
                self.assertEqual(n % d == 0, a == "Yes.")
                if i % 2:
                    self.assertEqual((d, n), last)
                last = (d, n)
            self.assertTrue(targets.isdisjoint(seen))
            seen.update(targets)
            for d in range(2, 13):
                self.assertEqual(labels[d, "Yes."], labels[d, "No."])
                self.assertGreater(labels[d, "Yes."], 0)

    def test_solver(self):
        for q, a in factor_rows()[2]:
            self.assertEqual(solve(q), a)
