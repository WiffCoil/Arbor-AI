"""Offline exact arithmetic. Only a small expression grammar is interpreted.

Each subexpression is represented as the affine pair (coefficient, constant).
The parser never compiles or executes user-supplied code.
"""

import ast
from decimal import Decimal, localcontext
from fractions import Fraction as F
from math import gcd, isqrt, lcm, factorial, comb, perm
import re
from statistics import mean, median, multimode

NUM = r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:/[0-9]+)?"


def _bound(n):
    if max(n.numerator.bit_length(), n.denominator.bit_length()) > 2048:
        raise ValueError("number too large")
    return n


def _format(n, decimal=False):
    n = F(n)
    if decimal and n.denominator != 1:
        d = n.denominator
        for factor in (2, 5):
            while d % factor == 0:
                d //= factor
        if d == 1:
            with localcontext() as context:
                context.prec = 2800
                return format(Decimal(n.numerator) / Decimal(n.denominator), "f")
    return str(n)


def _number(s):
    a, _, b = s.partition("/")
    return F(a) / F(b or 1)


def _parse(s):
    s = re.sub(r"(?<=[0-9)])\s*(?=[x(])|(?<=x)\s*(?=\()", "*", s.strip())
    s = s.replace("^", "**")
    if not re.fullmatch(r"[0-9. x()+*/%-]+", s) or re.search(r"[0-9]{81}", s):
        raise ValueError("invalid expression")
    tree = ast.parse(s, mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 120:
        raise ValueError("expression too large")

    def pair(a, b):
        return _bound(a), _bound(b)

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return F(0), F(ast.get_source_segment(s, node))
        if isinstance(node, ast.Name) and node.id == "x":
            return F(1), F(0)
        if isinstance(node, ast.UnaryOp):
            a, b = visit(node.operand)
            if isinstance(node.op, ast.USub):
                return -a, -b
            if isinstance(node.op, ast.UAdd):
                return a, b
        if isinstance(node, ast.BinOp):
            a, b = visit(node.left)
            c, d = visit(node.right)
            op = node.op
            if isinstance(op, ast.Add):
                return pair(a + c, b + d)
            if isinstance(op, ast.Sub):
                return pair(a - c, b - d)
            if isinstance(op, ast.Mult) and not (a and c):
                return pair(a * d + b * c, b * d)
            if isinstance(op, ast.Div) and not c:
                return pair(a / d, b / d)
            if not (a or c):
                if isinstance(op, ast.Pow) and d.denominator == 1 and abs(d) <= 64:
                    if not b and not d:
                        raise ValueError("indeterminate")
                    return pair(F(0), b ** int(d))
                if isinstance(op, ast.Mod):
                    return pair(F(0), b % d)
                if isinstance(op, ast.FloorDiv):
                    return pair(F(0), F(b // d))
        raise ValueError("unsupported operator")

    return visit(tree.body)


def _solve(s):
    s = " ".join(s.lower().split()).rstrip("?. ").replace("−", "-")
    s = s.replace("×", "*").replace("÷", "/").replace("²", "^2").replace("³", "^3")
    s = re.sub(
        r"^(?:please )?(?:what is|what's|calculate|evaluate|compute|find|solve(?: for x)?)\s*:?\s+",
        "",
        s,
    )
    s = re.sub(r"^the ", "", s)

    def fmt(n):
        return _format(n, "." in s)

    m = re.fullmatch(r"(?:factorial of ([0-9]+)|([0-9]+)(?:!| factorial))", s)
    if m:
        n = int(m[1] or m[2])
        return str(factorial(n)) if n <= 200 else None
    m = re.fullmatch(r"([0-9]+) (choose|permute) ([0-9]+)", s)
    if m:
        n, k = int(m[1]), int(m[3])
        if max(n, k) > 200:
            return None
        return str((comb if m[2] == "choose" else perm)(n, k))
    m = re.fullmatch(
        rf"(add|subtract|divide|multiply) ({NUM}) (and|to|from|by) ({NUM})", s
    )
    if m:
        a, b = _number(m[2]), _number(m[4])
        if m[1] == "add" and m[3] in ("and", "to"):
            return fmt(a + b)
        if m[1] == "subtract" and m[3] == "from":
            return fmt(b - a)
        if m[1] == "divide" and m[3] == "by":
            return fmt(a / b)
        if m[1] == "multiply" and m[3] in ("by", "and"):
            return fmt(a * b)
        return None
    m = re.fullmatch(rf"({NUM}) (squared|cubed)", s)
    if m:
        return fmt(_number(m[1]) ** (2 if m[2] == "squared" else 3))
    m = re.fullmatch(
        rf"(?:cbrt|cube root of|∛)\s*(?:\(([+-]?[0-9]+)\)|([+-]?[0-9]+))", s
    )
    if m:
        n = int(m[1] or m[2])
        lo, hi = 0, abs(n) + 1
        while hi - lo > 1:
            mid = (hi + lo) // 2
            if mid**3 <= abs(n):
                lo = mid
            else:
                hi = mid
        return str(-lo if n < 0 else lo) if lo**3 == abs(n) else f"∛({n})"
    s = re.sub(r"^(?:simplify|reduce) ", "", s)
    m = re.fullmatch(rf"({NUM})\s*(?:%|percent) of ({NUM})", s)
    if m:
        return fmt(_number(m[1]) * _number(m[2]) / 100)
    m = re.fullmatch(rf"what (?:percent|percentage) of ({NUM}) is ({NUM})", s)
    if m:
        return fmt(100 * _number(m[2]) / _number(m[1])) + "%"
    m = re.fullmatch(rf"(increase|decrease) ({NUM}) by ({NUM})\s*(?:%|percent)", s)
    if m:
        return fmt(
            _number(m[2])
            * (1 + (1 if m[1] == "increase" else -1) * _number(m[3]) / 100)
        )
    m = re.fullmatch(
        r"(?:simplify |reduce )?(?:ratio (?:of )?)?([0-9]+)\s*(?::| to )\s*([0-9]+)", s
    )
    if m:
        a, b = int(m[1]), int(m[2])
        g = gcd(a, b)
        return f"{a//g}:{b//g}" if g else "Undefined ratio."
    m = re.fullmatch(rf"(?:sqrt|square root of|√)\s*(?:\(({NUM})\)|({NUM}))", s)
    if m:
        n = _number(m[1] or m[2])
        if n < 0:
            return "No real square root."
        root = F(isqrt(n.numerator), isqrt(n.denominator))
        return fmt(root) if root * root == n else f"√({n})"
    m = re.fullmatch(
        r"(mean|average|median|mode|range|sum|product|gcd|gcf|lcm)(?: of |\s*\()(.+)", s
    )
    if m:
        op, raw = m.groups()
        if "(" in s:
            if not raw.endswith(")"):
                return None
            raw = raw[:-1]
        parts = re.split(r"\s*,\s*(?:and )?| and ", raw)
        if len(parts) > 32 or not all(re.fullmatch(NUM, p) for p in parts):
            return None
        values = [_number(p) for p in parts]
        if op in ("mean", "average"):
            return fmt(mean(values))
        if op == "median":
            return fmt(median(values))
        if op == "mode":
            return ", ".join(fmt(v) for v in sorted(multimode(values)))
        if op == "range":
            return fmt(max(values) - min(values))
        if op == "sum":
            return fmt(sum(values))
        if op == "product":
            value = F(1)
            for v in values:
                value = _bound(value * v)
            return fmt(value)
        if all(x.denominator == 1 for x in values):
            return str((lcm if op == "lcm" else gcd)(*map(int, values)))
        return None
    m = re.fullmatch(
        rf"(area|perimeter) of (?:a )?(rectangle|triangle)(?: with)? (?:length |base )?({NUM})(?: by | and | x | ?\* ?)(?:width |height )?({NUM})",
        s,
    )
    if m:
        a, b = _number(m[3]), _number(m[4])
        if min(a, b) < 0:
            return None
        if m[2] == "triangle":
            return fmt(a * b / 2) if m[1] == "area" else None
        return fmt(a * b if m[1] == "area" else 2 * (a + b))
    m = re.fullmatch(
        rf"(area|perimeter|circumference) of (?:a )?(square|circle)(?: with)? (?:side |radius )?({NUM})",
        s,
    )
    if m:
        n = _number(m[3])
        if n < 0:
            return None
        if m[2] == "circle":
            return fmt(n * n if m[1] == "area" else 2 * n) + "π"
        if m[1] != "circumference":
            return fmt(n * n if m[1] == "area" else 4 * n)
        return None
    for word, sign in (
        ("plus", "+"),
        ("minus", "-"),
        ("divided by", "/"),
        ("times", "*"),
        ("multiplied by", "*"),
        ("to the power of", "^"),
        ("mod", "%"),
        ("modulo", "%"),
    ):
        s = s.replace(" " + word + " ", sign)
    s = re.sub(r"(?<=[0-9)])\s*x\s*(?=[0-9])", "*", s)
    if "=" in s and "x" in s:
        left, right = s.split("=", 1)
        a, b = _parse(left)
        c, d = _parse(right)
        if a == c:
            return "All real numbers." if b == d else "No solution."
        return "x = " + fmt(_bound((d - b) / (a - c)))
    if "x" in s:
        return None
    return fmt(_parse(s)[1])


def solve(text):
    """Return a concise exact answer or None if the prompt is unsupported."""
    if not isinstance(text, str) or len(text) > 256:
        return None
    try:
        return _solve(text)
    except ZeroDivisionError:
        return "Undefined (division by zero)."
    except (ValueError, SyntaxError, OverflowError, RecursionError):
        return None
