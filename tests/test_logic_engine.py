import unittest
from spedicus.logic_engine import solve


class LogicTests(unittest.TestCase):
    def test_queries(self):
        for prompt, expected in [
            ("Is 4 greater than 2?", True),
            ("Are both 4 and 6 even?", True),
            ("Is 3/4 less than 0.75?", False),
            ("Is -4 odd?", False),
            ("Is -5 odd?", True),
            ("Is 2 a prime number?", True),
            ("Is 1 composite?", False),
            ("Is 49 prime?", False),
            ("Does 7 divide 42?", True),
            ("Is 42 divisible by 5?", False),
            ("Is 6 a factor of 18?", True),
            ("Is either 3 or 5 even?", False),
            ("Is neither 3 nor 5 even?", True),
            ("2 >= 2", True),
            ("not true or false and true", False),
            ("true xor (true and false)", True),
            ("if false then false", True),
            ("true -> false -> false", True),
            ("4 < 6 and 5 is odd", True),
            ("True iff False", False),
            ("All dogs are mammals. Spot is a dog. Is Spot a mammal?", True),
            ("No dogs are cats. Spot is a dog. Is Spot a cat?", False),
            ("If P then Q. P. Is Q true?", True),
        ]:
            with self.subTest(prompt=prompt):
                self.assertEqual(solve(prompt), "Yes." if expected else "No.")

    def test_seqs(self):
        self.assertEqual(solve("Next: 1, 2, 3"), "4 (assuming constant difference)")
        self.assertEqual(
            solve("What comes next: 2, 4, 8?"), "16 (assuming constant ratio)"
        )
        self.assertEqual(solve("next 1,1,2,3,5"), "8 (assuming sum of previous two)")

    def test_rejections(self):
        for prompt in [
            "0/0 = 1",
            "1+2",
            "3 < 4 < 5",
            "__import__('os')",
            "True or",
            "Are both 5 or 6 even?",
            "9" * 500,
            "not " * 100 + "true",
            "True or (False",
            "If P then Q. Q. Is P true?",
            "",
            "5 is odd!",
        ]:
            with self.subTest(prompt=prompt):
                self.assertIsNone(solve(prompt))
