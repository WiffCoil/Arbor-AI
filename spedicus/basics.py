"""Route a bounded, single-turn question to a local solver."""

from fractions import Fraction
import math
import re

from . import factors, logic_engine, math_engine


def discrete(q):
    q = re.sub(r"^(?:what is|calculate|find) ", "", q.lower().rstrip("?. "))
    conversion = re.fullmatch(
        r"(?:convert )?(-?\d+(?:\.\d+)?) *([a-z]+) (?:in|to) ([a-z]+)", q
    )
    if conversion:
        value, source, target = conversion.groups()
        for units in (
            {"mm": 1, "cm": 10, "m": 1000, "km": 1000000},
            {"mg": 1, "g": 1000, "kg": 1000000},
            {"s": 1, "min": 60, "h": 3600, "day": 86400},
            {"ml": 1, "l": 1000},
        ):
            if source in units and target in units:
                return f"{Fraction(value)*units[source]/units[target]} {target}"
    comparison = re.fullmatch(r"(?:is )?(.+?) *(<=|>=|!=|==|=|<|>) *(.+)", q)
    if comparison and "x" not in q:
        left, op, right = comparison.groups()
        a, b = math_engine.solve(left), math_engine.solve(right)
        if a and b:
            a, b = Fraction(a), Fraction(b)
            return (
                "Yes."
                if {
                    "=": a == b,
                    "==": a == b,
                    "!=": a != b,
                    "<": a < b,
                    ">": a > b,
                    "<=": a <= b,
                    ">=": a >= b,
                }[op]
                else "No."
            )
    match = re.fullmatch(r"(\d{1,3})\s*(ncr|npr)\s*(\d{1,3})", q)
    if match:
        n, op, k = match.groups()
        fn = math.comb if op == "ncr" else math.perm
        return str(fn(int(n), int(k)))
    match = re.fullmatch(r"(?:probability|chance) of (\d+) (?:out of|in) (\d+)", q)
    if match:
        a, b = map(int, match.groups())
        return str(Fraction(a, b)) if 0 <= a <= b and b else "Invalid event counts."
    match = re.fullmatch(
        r"\{([^{}]*)\}\s*(union|intersection|difference|∪|∩)\s*\{([^{}]*)\}", q
    )
    if match:
        a, op, b = match.groups()

        def parse(s):
            if not s.strip():
                return set()
            items = [i.strip() for i in s.split(",")]
            if any(not re.fullmatch(r"-?\d+", i) for i in items):
                raise ValueError
            return set(map(int, items))

        left, right = parse(a), parse(b)
        result = {
            "union": left | right,
            "∪": left | right,
            "intersection": left & right,
            "∩": left & right,
            "difference": left - right,
        }[op]
        return "{" + ", ".join(map(str, sorted(result))) + "}"
    return None


def solve(text):
    if not isinstance(text, str) or len(text) > 256:
        return None
    text = " ".join(text.split())
    if not text:
        return None
    for engine in (factors.solve, discrete, logic_engine.solve, math_engine.solve):
        try:
            answer = engine(text)
        except (ValueError, ArithmeticError, RecursionError):
            continue
        if answer is not None:
            return answer
    return None
