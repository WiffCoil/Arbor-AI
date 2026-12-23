"""School arithmetic for positive whole numbers through 10,000."""

import math
import re


def solve(text):
    q = text.lower().rstrip("?. ")
    match = re.fullmatch(
        r"(?:(?:what are|show|list|give me|find) )?(?:the )?(?:all )?(?:positive )?"
        r"(factors|factor pairs|common factors|greatest common factor|least common multiple)"
        r" (?:of|for) (\d{1,5})(?:(?: and |, *)(\d{1,5}))?",
        q,
    )
    if not match:
        return None
    task, left, right = match.groups()
    if (right is None) != (task in ("factors", "factor pairs")):
        return None
    a, b = int(left), int(right or 1)
    if min(a, b) < 1 or max(a, b) > 10000:
        return "Please use positive whole numbers from 1 through 10,000."
    if task == "greatest common factor":
        return str(math.gcd(a, b))
    if task == "least common multiple":
        return str(math.lcm(a, b))
    if task == "factor pairs":
        return ", ".join(
            f"{i} × {a//i}" for i in range(1, math.isqrt(a) + 1) if a % i == 0
        )
    n = math.gcd(a, b) if right else a
    return ", ".join(str(i) for i in range(1, n + 1) if n % i == 0)
