
"""Version 2: more deterministic handlers (reverse spelling, alternating swaps,
unit conversion, combinatorics, dates, digit sums), stricter arithmetic eval,
improved LLM code generation with a repair loop, direct-answer fallback."""

import re
import math
import datetime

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
    if "hex" in tl:
        return "0x%x" % n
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
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", tl)
    if not dice:
        return None
    if re.search(r"or\s+(?:higher|more)|at\s+least", tl):
        cmp = lambda t, x: t >= x
    elif re.search(r"or\s+(?:less|lower)|at\s+most", tl):
        cmp = lambda t, x: t <= x
    elif "exactly" in tl:
        cmp = lambda t, x: t == x
    else:
        return None
    m = re.search(r"(?:rolling|roll(?:ing)?)\s+(?:exactly\s+)?(\d+)", tl)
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


def _try_reverse(task):
    """Spell a word backward."""
    tl = task.lower()
    if "backward" not in tl and "backwards" not in tl and "reversed" not in tl and "reverse" not in tl:
        return None
    # word after the last colon, or after "word", or a quoted word
    m = re.search(r":\s*([A-Za-z]+)\s*\.?\s*$", task)
    if not m:
        m = re.search(r'"([A-Za-z]+)"', task)
    if not m:
        m = re.search(r"\bword\s+([A-Za-z]+)\b", task)
    if not m:
        return None
    w = m.group(1)
    if len(w) < 2 or len(w) > 40:
        return None
    return w[::-1]


def _try_alternating(task):
    """Minimum swaps to make a binary string alternating, or -1."""
    if "alternating" not in task.lower():
        return None
    cands = re.findall(r"(?<![0-9a-zA-Z])[01]{4,}(?![0-9a-zA-Z])", task)
    if not cands:
        return None
    s = cands[-1]
    zeros, ones = s.count("0"), s.count("1")
    if abs(zeros - ones) > 1:
        return "-1"
    best = None
    for start in "01":
        if (zeros if start == "0" else ones) < (len(s) + 1) // 2:
            continue
        mism = sum(1 for i, c in enumerate(s) if c != ("0" if (i % 2 == 0) == (start == "0") else "1"))
        mism = sum(1 for i, c in enumerate(s) if c != (start if i % 2 == 0 else ("1" if start == "0" else "0")))
        swaps = mism // 2
        if best is None or swaps < best:
            best = swaps
    if best is None:
        return "-1"
    return str(best)


# length in metres of common units
_UNITS = {
    "mm": 0.001, "millimeter": 0.001, "millimetre": 0.001, "millimeters": 0.001,
    "cm": 0.01, "centimeter": 0.01, "centimetre": 0.01, "centimeters": 0.01,
    "m": 1.0, "meter": 1.0, "metre": 1.0, "meters": 1.0, "metres": 1.0,
    "km": 1000.0, "kilometer": 1000.0, "kilometre": 1000.0, "kilometers": 1000.0,
    "in": 0.0254, "inch": 0.0254, "inches": 0.0254,
    "ft": 0.3048, "foot": 0.3048, "feet": 0.3048,
    "yd": 0.9144, "yard": 0.9144, "yards": 0.9144,
    "mi": 1609.344, "mile": 1609.344, "miles": 1609.344,
}
# mass in grams
_UNITS_MASS = {
    "mg": 0.001, "milligram": 0.001, "milligrams": 0.001,
    "g": 1.0, "gram": 1.0, "grams": 1.0,
    "kg": 1000.0, "kilogram": 1000.0, "kilograms": 1000.0,
    "lb": 453.59237, "pound": 453.59237, "pounds": 453.59237, "lbs": 453.59237,
    "oz": 28.349523125, "ounce": 28.349523125, "ounces": 28.349523125,
}
# time in seconds
_UNITS_TIME = {
    "s": 1.0, "sec": 1.0, "second": 1.0, "seconds": 1.0,
    "min": 60.0, "minute": 60.0, "minutes": 60.0,
    "h": 3600.0, "hr": 3600.0, "hour": 3600.0, "hours": 3600.0,
    "day": 86400.0, "days": 86400.0, "week": 604800.0, "weeks": 604800.0,
}


def _lookup_unit(name):
    n = name.lower().strip(".")
    for table in (_UNITS, _UNITS_MASS, _UNITS_TIME):
        if n in table:
            return table
    return None


def _try_units(task):
    """Convert a quantity between units."""
    m = re.search(r"convert\s+([\d.,]+)\s*([a-zA-Z]+)\s+to\s+([a-zA-Z]+)", task.lower())
    if not m:
        m = re.search(r"how many\s+([a-zA-Z]+)\s+(?:are\s+)?in\s+([\d.,]+)\s*([a-zA-Z]+)", task.lower())
        if m:
            m = re.search(r"how many\s+([a-zA-Z]+)\s+(?:are\s+)?in\s+([\d.,]+)\s*([a-zA-Z]+)", task.lower())
            to_u, val, from_u = m.group(1), m.group(2), m.group(3)
        else:
            return None
    else:
        val, from_u, to_u = m.group(1), m.group(2), m.group(3)
    try:
        x = float(val.replace(",", ""))
    except ValueError:
        return None
    t1 = _lookup_unit(from_u)
    t2 = _lookup_unit(to_u)
    if t1 is None or t2 is None or t1 is not t2:
        return None
    y = x * t1[from_u.lower().strip(".")] / t2[to_u.lower().strip(".")]
    if y == int(y):
        return str(int(y))
    return ("%.6f" % y).rstrip("0").rstrip(".")


def _try_combinatorics(task):
    """Count permutations/combinations."""
    tl = task.lower()
    if "way" not in tl and "how many" not in tl:
        return None
    m = re.search(r"(\d+)\s*(?:choose|c\(|c)\s*(\d+)", tl)
    if not m:
        m = re.search(r"choose\s+(\d+)\s+(?:items?\s+)?from\s+(?:a\s+(?:set|pool)\s+of\s+)?(\d+)", tl)
        if m:
            m = (m.group(2), m.group(1))
            m = re.search(r"(\d+)", "x")  # placeholder, handled below
    if m and tl and re.search(r"(\d+)\s*(?:choose|c\(|c)\s*(\d+)", tl):
        m = re.search(r"(\d+)\s*(?:choose|c\(|c)\s*(\d+)", tl)
        n, k = int(m.group(1)), int(m.group(2))
        if "permut" in tl or "order" in tl:
            return str(math.perm(n, k))
        return str(math.comb(n, k))
    if re.search(r"permut\w* of (\d+)", tl):
        n = int(re.search(r"permut\w* of (\d+)", tl).group(1))
        return str(math.factorial(n))
    if "permut" in tl:
        m = re.search(r"arrange\s+(\d+)\s+.*?from\s+(\d+)", tl) or re.search(r"(\d+)\s+items?\s+.*?(\d+)\s+items?", tl)
        if m:
            k, n = int(m.group(1)), int(m.group(2))
            return str(math.perm(n, k))
    return None


def _try_dates(task):
    """Day of week, or days between dates."""
    tl = task.lower()
    m = re.search(r"(what day of the week|day of the week).*?(\d{4})-(\d{2})-(\d{2})", tl)
    if not m:
        m = re.search(r"(what day of the week|day of the week).*?(\w+)\s+(\d{1,2}),?\s*(\d{4})", tl)
        if m:
            try:
                d = datetime.datetime.strptime(m.group(2)[:3] + " " + m.group(3) + " " + m.group(4), "%b %d %Y")
            except ValueError:
                return None
            return d.strftime("%A")
    else:
        try:
            d = datetime.date(int(m.group(2)), int(m.group(3)), int(m.group(4)))
        except ValueError:
            return None
        return d.strftime("%A")
    m = re.search(r"how many days\s+(?:are\s+)?(?:there\s+)?(?:between|from)\s+(\d{4})-(\d{2})-(\d{2})\s+(?:and|to)\s+(\d{4})-(\d{2})-(\d{2})", tl)
    if m:
        try:
            d1 = datetime.date(*map(int, m.groups()[:3]))
            d2 = datetime.date(*map(int, m.groups()[3:]))
        except ValueError:
            return None
        return str(abs((d2 - d1).days))
    return None


def _try_digit_sum(task):
    tl = task.lower()
    if "digit sum" not in tl and "sum of the digits" not in tl and "sum of its digits" not in tl:
        return None
    m = re.search(r"(\d+)", tl)
    if not m:
        return None
    return str(sum(int(c) for c in m.group(1)))


def _code_answer(task, env):
    """Have the small model write a program that prints the answer; run it."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints exactly the final answer and nothing else. "
        "Do the arithmetic explicitly in the code (write out the formula with the actual "
        "numbers from the task). No input(), no explanation, no example usage.\n\nTask: " + task[:1500]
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
    for handler in (_try_eval, _try_base, _try_bits, _try_dice, _try_reverse,
                    _try_alternating, _try_units, _try_combinatorics, _try_dates,
                    _try_digit_sum):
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
        "Keep the deterministic handlers (_try_eval, _try_base, _try_bits, _try_dice) and add more handlers for other "
        "task families you can detect with regex and compute exactly with the standard library (e.g. unit conversion, "
        "permutation/combinatorics counting, date arithmetic, digit sums). Keep the LLM code-generation fallback and the "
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
