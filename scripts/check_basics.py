"""Score the deterministic solver separately from Spedicus's neural model.

Run from the repository root with python scripts/check_basics.py. The first
suite reuses v0.4's 500 problems for comparison. The second is a separate,
fixed set of supported-format exercises. Neither suite measures open-ended
reasoning. Unanswered prompts count as misses. Every miss is listed in JSON.
"""

from decimal import Decimal
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def exercises():
    """Independent labels, with operands beyond v0.4's two-digit range."""
    for i in range(1, 21):
        a, b = 137 + 17 * i, 101 + 9 * i
        yield "addition", f"What is {a} + {b}?", a + b
        yield "subtraction", f"What is {b} - {a}?", b - a
        yield "multiplication", f"What is {a} * {b}?", a * b
        yield "division", f"What is {a * b} / {b}?", a
        yield "precedence", f"What is {a} - {i} * 3?", a - i * 3
        yield "grouping", f"What is ({a} - {i}) * 3?", (a - i) * 3
        yield "signed", f"What is -{a} + {b}?", b - a
        yield "decimals", f"What is {i}.2 + 0.45?", Decimal(i) + Decimal("0.65")
        yield "fractions", f"What is 1/{i + 1} + 1/7?", Fraction(1, i + 1) + Fraction(
            1, 7
        )
        yield "percent", f"What is {i}% of {a}?", Fraction(i * a, 100)
        yield "powers", f"What is {i}^3?", i**3
        yield "roots", f"What is sqrt({a*a})?", a
        yield "linear", f"Solve {i+1}x + 5 = {(i+1)*(i-10)+5}", i - 10
        yield "mean", f"What is the mean of {a}, {a+4}, {a+8}?", a + 4
        left, right = (a, b) if i % 2 else (b, a)
        yield "comparison", f"Is {left} greater than {right}?", left > right
        yield "parity", f"Are both {a} and {b} even?", a % 2 == b % 2 == 0
        n = a * i + (i % 2)
        yield "divisibility", f"Is {n} divisible by {a}?", i % 2 == 0
    primes = {101, 103, 107, 109, 113, 127, 131, 137, 139, 149}
    for n in sorted(primes | {100, 102, 105, 111, 115, 119, 121, 125, 133, 143}):
        yield "primality", f"Is {n} prime?", n in primes
    for p, q in product((True, False), repeat=2):
        yield "boolean", f"{p} AND {q}", p and q
        yield "boolean", f"{p} OR {q}", p or q
        yield "boolean", f"{p} XOR {q}", p != q
        yield "boolean", f"{p} implies {q}", not p or q
        yield "boolean", f"NOT ({p} OR {q})", not (p or q)


def matches(kind, expected, actual):
    if actual is None:
        return False
    s = str(actual).strip().lower()
    if isinstance(expected, bool):
        return s.rstrip(".") in ({"true", "yes"} if expected else {"false", "no"})
    if kind == "linear" and s.partition("=")[0].strip() == "x":
        s = s.partition("=")[2].strip()
    try:
        return Fraction(s) == Fraction(expected)
    except (ValueError, ZeroDivisionError):
        return False


def score(rows, solve, *, exact=False):
    groups, misses = {}, []
    for kind, prompt, expected in rows:
        result = solve(prompt)
        counts = groups.setdefault(kind, {"correct": 0, "total": 0})
        counts["total"] += 1
        correct = result == expected if exact else matches(kind, expected, result)
        if correct:
            counts["correct"] += 1
        else:
            misses.append(
                dict(
                    category=kind, prompt=prompt, expected=str(expected), actual=result
                )
            )
    total = sum(g["total"] for g in groups.values())
    return dict(
        correct=total - len(misses), total=total, categories=groups, misses=misses
    )


if __name__ == "__main__":
    from spedicus.basics import solve
    from scripts.extend_core import dataset

    old = ((p.operation, p.prompt, p.answer) for p in dataset()[2])
    report = {
        "method": "Deterministic solver only. No neural inference.",
        "v04_exact": score(old, solve, exact=True),
        "additional_equivalent": score(exercises(), solve),
    }
    print(json.dumps(report, indent=2))
