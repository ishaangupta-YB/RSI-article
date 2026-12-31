
"""Version 2: more deterministic handlers, fixed dice/hex bugs, then LLM-written
Python programs, then a direct LLM answer as last resort."""

import re
import math
from fractions import Fraction
from decimal import Decimal, getcontext
from itertools import permutations

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def _fmt(n, task):
    """Format an integer result the way the task seems to ask for."""
    tl = task.lower()
    if "hex" in tl or "hexadecimal" in tl:
        return ("-0x%x" % abs(n)) if n < 0 else ("0x%x" % n)
    if "binary" in tl:
        return bin(n)
    return str(n)


def _eval_one(text):
    """Safely evaluate an integer arithmetic expression, or return None."""
    text = text.strip().rstrip(".").strip()
    if not text:
        return None
    if not re.fullmatch(r"[0-9a-fA-FxX()<>\s+\-*/%&|^~]+", text):
        return None
    if not re.search(r"[+\-*/%&|^~<>]", text):
        return None
    try:
        v = eval(text, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return v


def _try_eval(task):
    """Pure arithmetic expression anywhere in the task."""
    for line in [task] + task.splitlines():
        v = _eval_one(line)
        if v is not None:
            return _fmt(v, task)
    return None


def _to_base(n, b):
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    if n == 0:
        return "0"
    neg = n < 0
    n = abs(n)
    out = ""
    while n:
        out = digs[n % b] + out
        n //= b
    return ("-" if neg else "") + out


def _try_base(task):
    m = re.search(r"base[-\s]?(\d+)\s*(?:number|numeral)?\s*([0-9a-z]+)\s+to\s+base[-\s]?(\d+)", task.lower())
    if not m:
        return None
    fb, s, tb = int(m.group(1)), m.group(2), int(m.group(3))
    if fb < 2 or fb > 36 or tb < 2 or tb > 36:
        return None
    try:
        n = int(s, fb)
    except ValueError:
        return None
    return _to_base(n, tb)


def _try_bits(task):
    tl = task.lower()
    m = re.search(r"how many\s+1\s+bits.*?number\s+(\d+)", tl)
    if not m:
        m = re.search(r"1\s+bits?\s+(?:in|of)\s+(?:the\s+)?(?:binary\s+representation\s+of\s+)?(?:the\s+)?number\s+(\d+)", tl)
    if not m:
        return None
    return bin(int(m.group(1))).count("1")


def _try_dice(task):
    tl = task.lower()
    if "odds" not in tl and "probability" not in tl and "chance" not in tl:
        return None
    # Remove parenthetical examples like "(... that '1d6' represents ...)"
    clean = re.sub(r"\([^)]*\)", " ", tl)
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", clean)
    if not dice:
        return None
    if re.search(r"or\s+(?:higher|more)|at\s+least", clean):
        cmp = lambda t, x: t >= x
    elif re.search(r"or\s+(?:less|lower)|at\s+most", clean):
        cmp = lambda t, x: t <= x
    elif "exactly" in clean:
        cmp = lambda t, x: t == x
    else:
        return None
    m = re.search(r"(?:rolling|roll(?:ing)?)\s+(?:exactly\s+)?(\d+)", clean)
    if not m:
        return None
    target = int(m.group(1))
    dist = {0: 1}
    for k, s in dice:
        for _ in range(int(k)):
            nd = {}
            for t, c in dist.items():
                for v in range(1, int(s) + 1):
                    nd[t + v] = nd.get(t + v, 0) + c
            dist = nd
    total = sum(dist.values())
    hit = sum(c for t, c in dist.items() if cmp(t, target))
    if total == 0:
        return None
    g = math.gcd(hit, total)
    return "%d/%d" % (hit // g, total // g)


def _try_coins(task):
    """Probability of exactly k heads in n fair coin flips."""
    tl = task.lower()
    if "coin" not in tl and "heads" not in tl:
        return None
    m = re.search(r"exactly\s+(\d+)\s+heads?\s+(?:in|from)\s+(\d+)", tl)
    if not m:
        m = re.search(r"probability.*?exactly\s+(\d+).*?(\d+)\s*(?:fair\s*)?coin\s+flips?", tl)
    if not m:
        return None
    k, n = int(m.group(1)), int(m.group(2))
    if not (0 <= k <= n):
        return None
    fr = Fraction(math.comb(n, k), 2 ** n)
    # Exact decimal when it terminates (denominator only 2s and 5s)
    d = fr.denominator
    while d % 2 == 0:
        d //= 2
    while d % 5 == 0:
        d //= 5
    if d == 1:
        getcontext().prec = 60
        return str(Decimal(fr.numerator) / Decimal(fr.denominator))
    return "%d/%d" % (fr.numerator, fr.denominator)


def _try_alternating(task):
    """Minimum swaps to make a binary string alternating (or -1)."""
    if "alternat" not in task.lower():
        return None
    cands = re.findall(r'"([01]+)"', task) + re.findall(r"(?<![\d\w])([01]{6,})(?![\d\w])", task)
    if not cands:
        return None
    s = max(cands, key=len)
    z, o = s.count("0"), s.count("1")
    if abs(z - o) > 1:
        return "-1"
    best = None
    for first in "01":
        mism = sum(1 for i, c in enumerate(s) if c != ("01"[(i + ("1" == first)) % 2]))
        if mism % 2 == 0:
            v = mism // 2
            if best is None or v < best:
                best = v
    if best is None:
        return "-1"
    return str(best)


def _try_digitsum(task):
    tl = task.lower()
    if not re.search(r"digit\s+sum|sum\s+of\s+(?:the\s+)?digits", tl):
        return None
    m = re.search(r"\b(\d{2,})\b", tl)
    if not m:
        return None
    return str(sum(int(c) for c in m.group(1)))


UNITS = {
    # length (base: meter)
    "mm": 0.001, "millimeter": 0.001, "millimeters": 0.001, "millimetre": 0.001, "millimetres": 0.001,
    "cm": 0.01, "centimeter": 0.01, "centimeters": 0.01, "centimetre": 0.01, "centimetres": 0.01,
    "m": 1.0, "meter": 1.0, "meters": 1.0, "metre": 1.0, "metres": 1.0,
    "km": 1000.0, "kilometer": 1000.0, "kilometers": 1000.0, "kilometre": 1000.0, "kilometres": 1000.0,
    "in": 0.0254, "inch": 0.0254, "inches": 0.0254,
    "ft": 0.3048, "foot": 0.3048, "feet": 0.3048,
    "yd": 0.9144, "yard": 0.9144, "yards": 0.9144,
    "mi": 1609.344, "mile": 1609.344, "miles": 1609.344,
    # mass (base: gram)
    "mg": 0.001, "milligram": 0.001, "milligrams": 0.001,
    "g": 1.0, "gram": 1.0, "grams": 1.0,
    "kg": 1000.0, "kilogram": 1000.0, "kilograms": 1000.0,
    "lb": 453.59237, "pound": 453.59237, "pounds": 453.59237,
    "oz": 28.349523125, "ounce": 28.349523125, "ounces": 28.349523125,
    # time (base: second)
    "ms": 0.001, "millisecond": 0.001, "milliseconds": 0.001,
    "s": 1.0, "sec": 1.0, "second": 1.0, "seconds": 1.0,
    "min": 60.0, "minute": 60.0, "minutes": 60.0,
    "h": 3600.0, "hr": 3600.0, "hour": 3600.0, "hours": 3600.0,
    "day": 86400.0, "days": 86400.0,
    # volume (base: liter)
    "ml": 0.001, "milliliter": 0.001, "milliliters": 0.001,
    "l": 1.0, "liter": 1.0, "liters": 1.0, "litre": 1.0, "litres": 1.0,
}


def _try_units(task):
    tl = task.lower()
    if "convert" not in tl and "how many" not in tl:
        return None
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*([a-z]+)\s*(?:to|in|into)\s*([a-z]+)", tl)
    if not m:
        return None
    val, a, b = m.group(1), m.group(2), m.group(3)
    if a not in UNITS or b not in UNITS:
        return None
    # must be same dimension: compare rough magnitude class via known groups
    groups = [("meter", "mm", "millimeter", "millimetre", "cm", "centimeter", "centimetre",
               "m", "km", "in", "inch", "ft", "foot", "yd", "yard", "mi", "mile"),
              ("gram", "mg", "kg", "lb", "pound", "oz", "ounce"),
              ("second", "ms", "min", "h", "hr", "day"),
              ("liter", "ml")]
    ga = next((g for g in groups if a in g), None)
    gb = next((g for g in groups if b in g), None)
    if ga is None or ga != gb:
        return None
    r = float(val) * UNITS[a] / UNITS[b]
    if r == int(r):
        return str(int(r))
    return ("%.6f" % r).rstrip("0").rstrip(".")


def _code_answer(task, env):
    """Have the small model write a program that prints the answer; run it."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints exactly the final answer and nothing else. "
        "No input(), no explanation, no example usage.\n\nTask: " + task[:1500]
    )
    code = env.small(prompt, temperature=0.0, max_tokens=400)
    if FENCE in code:
        parts = [p for p in code.split(FENCE) if p.strip()]
        if parts:
            code = max(parts, key=len)
            code = code.split("\n", 1)[1] if code.lower().startswith("python") else code
    run = env.python(code)
    out = (run.get("stdout") or "").strip()
    if out:
        return out.splitlines()[-1].strip()
    err = (run.get("stderr") or "")[:400]
    if err:
        code2 = env.small(
            prompt + "\n\nPrevious attempt:\n" + code[:800] + "\nIt failed with:\n" + err +
            "\nReply with the full corrected program only.",
            temperature=0.0, max_tokens=400)
        run2 = env.python(code2)
        out2 = (run2.get("stdout") or "").strip()
        if out2:
            return out2.splitlines()[-1].strip()
    return None


def _direct(task, env):
    r = env.small(task + "\n\nReply with only the final answer, nothing else.")
    return r.strip().splitlines()[-1].strip() if r.strip() else ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for handler in (_try_eval, _try_base, _try_bits, _try_dice, _try_coins,
                    _try_alternating, _try_digitsum, _try_units):
        try:
            r = handler(task)
        except Exception:
            r = None
        if r is not None:
            return str(r)
    try:
        a = _code_answer(task, env)
    except Exception:
        a = None
    if a:
        return a
    try:
        return _direct(task, env)
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep the deterministic handlers (_try_eval, _try_base, _try_bits, _try_dice, _try_coins, "
        "_try_alternating, _try_digitsum, _try_units) and add more handlers for other "
        "task families you can detect with regex and compute exactly with the standard library (e.g. permutation/combinatorics counting, "
        "date arithmetic, prime checks, GCD/LCM). Keep the LLM code-generation fallback and the "
        "direct-answer fallback. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        return extract(env.big(prompt))
    except Exception:
        return source
