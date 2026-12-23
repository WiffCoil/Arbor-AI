"""Small, bounded, deterministic logic language. No model or code execution."""

from fractions import Fraction
from math import isqrt
import operator
import re

_INT = r"[+-]?[0-9]{1,12}"
_NUM = rf"{_INT}(?:\.[0-9]{{1,12}}|/[1-9][0-9]{{0,11}})?"
_WORD = r"[a-z]{1,32}"
_OPS = {
    "greater than or equal to": ">=",
    "less than or equal to": "<=",
    "at least": ">=",
    "at most": "<=",
    "greater than": ">",
    "less than": "<",
    "smaller than": "<",
    "larger than": ">",
    "not equal to": "!=",
    "equal to": "=",
    "equals": "=",
    "≥": ">=",
    "≤": "<=",
    "≠": "!=",
}
_COMPARE = {
    "<": operator.lt,
    ">": operator.gt,
    "<=": operator.le,
    ">=": operator.ge,
    "=": operator.eq,
    "==": operator.eq,
    "!=": operator.ne,
}
_TOKEN = re.compile(rf"{_NUM}|<->|->|<=|>=|!=|==|[=()<>]|[a-z]+")
_PRECEDENCE = {"iff": 1, "<->": 1, "implies": 2, "->": 2, "or": 3, "xor": 4, "and": 5}


def _yes(value):
    return "Yes." if value else "No."


def _predicate(n, kind):
    if kind in ("even", "odd"):
        return n % 2 == int(kind == "odd")
    if n < 2:
        return False
    if n > 10**9:
        raise ValueError
    prime = n == 2 or (n % 2 == 1 and all(n % k for k in range(3, isqrt(n) + 1, 2)))
    return prime if kind == "prime" else not prime


def _boolean(text):
    for phrase, replacement in _OPS.items():
        text = text.replace(phrase, replacement)
    for symbol, word in (
        ("&&", "and"),
        ("||", "or"),
        ("¬", "not"),
        ("∧", "and"),
        ("∨", "or"),
        ("⊕", "xor"),
        ("→", "->"),
        ("↔", "<->"),
    ):
        text = text.replace(symbol, f" {word} ")
    tokens = _TOKEN.findall(text)
    if not tokens or len(tokens) > 80 or "".join(tokens) != text.replace(" ", ""):
        raise ValueError
    pos = 0

    def take():
        nonlocal pos
        if pos >= len(tokens):
            raise ValueError
        pos += 1
        return tokens[pos - 1]

    def parse(minimum=1):
        token = take()
        if token == "not":
            lhs = not parse(6)
        elif token == "(":
            lhs = parse()
            if take() != ")":
                raise ValueError
        elif token in ("true", "false"):
            lhs = token == "true"
        else:
            if not re.fullmatch(_NUM, token):
                raise ValueError
            op = take()
            if op == "is":
                op = take()
            if op in ("even", "odd", "prime", "composite") and re.fullmatch(
                _INT, token
            ):
                lhs = _predicate(int(token), op)
            elif op in _COMPARE:
                rhs = take()
                if not re.fullmatch(_NUM, rhs):
                    raise ValueError
                lhs = _COMPARE[op](Fraction(token), Fraction(rhs))
            else:
                raise ValueError
        while pos < len(tokens) and _PRECEDENCE.get(tokens[pos], 0) >= minimum:
            op = take()
            rhs = parse(_PRECEDENCE[op] + int(op not in ("->", "implies")))
            if op == "and":
                lhs = lhs and rhs
            elif op == "or":
                lhs = lhs or rhs
            elif op == "xor":
                lhs = lhs != rhs
            elif op in ("->", "implies"):
                lhs = not lhs or rhs
            else:
                lhs = lhs == rhs
        return lhs

    value = parse()
    if pos != len(tokens):
        raise ValueError
    return value


def _sequence(text):
    match = re.fullmatch(
        rf"(?:next(?: term)?|what comes next|what is next)(?: in(?: the)? sequence)?[: ]+"
        rf"({_INT}(?:, *{_INT}){{2,19}})(?:,? *\.\.\.|,)?",
        text,
    )
    if not match:
        return None
    terms = [int(item) for item in match[1].split(",")]
    pairs = list(zip(terms, terms[1:]))
    if len({b - a for a, b in pairs}) == 1:
        value, pattern = 2 * terms[-1] - terms[-2], "constant difference"
    elif all(a for a, b in pairs) and len({Fraction(b, a) for a, b in pairs}) == 1:
        value, pattern = Fraction(terms[-1] ** 2, terms[-2]), "constant ratio"
    elif len(terms) >= 4 and all(a + b == c for (a, b), c in zip(pairs, terms[2:])):
        value, pattern = sum(terms[-2:]), "sum of previous two"
    else:
        return None
    return f"{value} (assuming {pattern})"


def _solve(text):
    if text.startswith(("what comes next", "what is next", "next ", "next:")):
        return _sequence(text)
    # A membership conclusion follows only when both premises match the query.
    match = re.fullmatch(
        rf"(all|no) ({_WORD}) are ({_WORD})[.;,] +({_WORD}) is (?:a |an )?({_WORD})[.;,] +"
        rf"is ({_WORD}) (?:a |an )?({_WORD})",
        text,
    )
    if match:
        rule, source, target, name, member, subject, asked = match.groups()
        if (
            name == subject
            and source in (member, member + "s")
            and target in (asked, asked + "s")
        ):
            return _yes(rule == "all")
        return None
    match = re.fullmatch(
        rf"if ({_WORD}) then ({_WORD})[.;,] +({_WORD})[.;,] +(?:is )?({_WORD})(?: true)?",
        text,
    )
    if match:
        a, b, given, asked = match.groups()
        if a == given and b == asked:
            return "Yes."
        return None
    text = re.sub(r"^(?:is it true that|is|are|what is|evaluate|does) +", "", text)
    match = re.fullmatch(
        rf"(both|either|neither) ({_INT}) (and|or|nor) ({_INT}) (even|odd|prime|composite)",
        text,
    )
    if match:
        quant, a, link, b, kind = match.groups()
        if link != {"both": "and", "either": "or", "neither": "nor"}[quant]:
            return None
        left, right = _predicate(int(a), kind), _predicate(int(b), kind)
        return _yes(
            {
                "both": left and right,
                "either": left or right,
                "neither": not (left or right),
            }[quant]
        )
    match = re.fullmatch(
        rf"({_INT}) (?:is )?(divisible by|a multiple of|a factor of|divides?|divide evenly into) ({_INT})",
        text,
    )
    if match:
        a, op, b = match.groups()
        n, d = int(a), int(b)
        if op not in ("divisible by", "a multiple of"):
            n, d = d, n
        if not d:
            return (
                "Yes."
                if op == "a multiple of" and n == 0
                else "No." if op == "a multiple of" else "Undefined for divisor zero."
            )
        return _yes(n % d == 0)
    text = re.sub(r"\ba (prime|composite) number\b", r"\1", text)
    if text.startswith("if ") and text.count(" then ") == 1:
        a, b = text[3:].split(" then ")
        text = f"({a}) implies ({b})"
    return _yes(_boolean(text))


def solve(text: str) -> str | None:
    """Answer a supported predicate, deduction or sequence. Decline unknown syntax."""
    if not isinstance(text, str) or len(text) > 512:
        return None
    text = " ".join(text.lower().replace("−", "-").split()).removesuffix("?").strip()
    try:
        return _solve(text)
    except (ValueError, ZeroDivisionError):
        return None
