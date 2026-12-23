import unittest
from spedicus.math_engine import solve


class MathTests(unittest.TestCase):
    def test_arithmetic(self):
        for q, expected in [
            ("What is 3 + 8?", "11"),
            ("What is 12 * 8?", "96"),
            ("8 - 12", "-4"),
            ("12 x 3", "36"),
            ("0.1 + 0.2", "0.3"),
            ("-2^2", "-4"),
            ("2^3^2", "512"),
            ("3/4 + 1/6", "11/12"),
            ("2(1+3) / 4", "2"),
            ("What is 3 divided by 6?", "1/2"),
            ("sqrt(81)", "9"),
            ("square root of 9/16", "3/4"),
            ("2^-3", "1/8"),
            ("3 mod 2", "1"),
            ("4/0", "Undefined (division by zero)."),
            ("5 percent of 60", "3"),
            ("25% of 80", "20"),
            ("increase 80 by 5%", "84"),
            ("what percent of 50 is 10?", "20%"),
            ("Simplify 24:36", "2:3"),
            ("What is 15 × 4?", "60"),
        ]:
            with self.subTest(q=q):
                self.assertEqual(solve(q), expected)

    def test_equations(self):
        for q, out in [
            ("solve 3x + 2 = 14", "x = 4"),
            ("2(x-1)=3", "x = 5/2"),
            ("x=x+1", "No solution."),
            ("x/2=x/2", "All real numbers."),
        ]:
            self.assertEqual(solve(q), out)

    def test_stats_shapes(self):
        for q, out in [
            ("median of 1, 6, 7, 8", "13/2"),
            ("mean of 1, 2, 3", "2"),
            ("gcd(24, 36)", "12"),
            ("lcm of 3 and 8", "24"),
            ("area of a triangle with base 6 and height 4", "12"),
            ("area of a circle with radius 3", "9π"),
            ("perimeter of rectangle 5 by 6", "22"),
        ]:
            self.assertEqual(solve(q), out)

    def test_additional_operations(self):
        for q, expected in [
            ("5!", "120"),
            ("5 choose 2", "10"),
            ("divide 9 by 4", "9/4"),
            ("subtract 3 from 9", "6"),
            ("2 cubed", "8"),
            ("cube root of -27", "-3"),
            ("cbrt(64)", "4"),
            ("Simplify 9/15", "3/5"),
            ("201!", None),
        ]:
            self.assertEqual(solve(q), expected)

    def test_unsupported(self):
        for q in [
            "__import__('os')",
            "x*x=4",
            "2**10000000",
            "9" * 300,
            "(1).__class__",
            "3/",
            "What is your name?",
            "1e300",
            "()",
            "x/x=2",
            "9^9^9",
        ]:
            self.assertIsNone(solve(q))
