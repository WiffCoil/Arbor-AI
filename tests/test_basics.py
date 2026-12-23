import unittest
from spedicus.basics import solve


class Basics(unittest.TestCase):
    def test_discrete(self):
        for prompt, answer in [
            ("5 choose 3", "10"),
            ("5 permute 3", "60"),
            ("Probability of 6 out of 9", "2/3"),
            ("{3,2} union {1,3}", "{1, 2, 3}"),
            ("{-2,0} intersection {0}", "{0}"),
            ("{1} difference {1}", "{}"),
            ("What is your name?", None),
            ("9" * 300, None),
            ("Is 8 greater than 4?", "Yes."),
            ("What is 10 + 5?", "15"),
        ]:
            with self.subTest(prompt=prompt):
                self.assertEqual(solve(prompt), answer)
