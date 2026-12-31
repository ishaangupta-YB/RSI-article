
"""Version 2: more deterministic handlers (bases incl. named bases, dice fixed,
string reversal, digit sums, combinatorics, dates, units, gcd/lcm, percent),
an LLM-extracted arithmetic-expression handler for word problems, then LLM
code generation and a direct LLM answer as last resorts."""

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


def _fmt_num(x):
    """Format a possibly-float result compactly; integral values lose the .0."""
    if isinstance(x, float):
        if abs(x - round(x)) < 1e-9:
            return str(int(round(x)))
        s = ("%.6f" % x).rstrip("0").rstrip(".")
        return s
    return str(x)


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


_NAMED_BASES = [("hexadecimal", 16), ("hex", 16), ("binary", 2), ("octal", 8), ("decimal", 10)]


def _target_base(text):
    tl = text.lower()
    m = re.search(r"to\s+base[-\s]?(\d+)", tl)
    if m:
        return int(m.group(1))
    for name, b in _NAMED_BASES:
        if re.search(r"to\s+(?:the\s+)?" + name, tl):
            return b
    return None


def _try_base(task):
    tl = task.lower()
    tb = _target_base(tl)
    if tb is None or tb < 2 or tb > 36:
        return None
    m = re.search(r"base[-\s]?(\d+)\s*(?:number|numeral)?\s+([0-9a-z]+)", tl)
    if m:
        fb, s = int(m.group(1)), m.group(2)
    else:
        m2 = re.search(r"(?:number\s+)?([0-9a-z]+)\s+from\s+base[-\s]?(\d+)", tl)
        if m2:
            s, fb = m2.group(1), int(m2.group(2))
        else:
            m3 = re.search(r"convert\s+(?:the\s+)?(?:base[-\s]?(\d+)\s+)?number\s+([0-9a-z]+)", tl)
            if not m3:
                return None
            fb = int(m3.group(1)) if m3.group(1) else 10
            s = m3.group(2)
    if fb < 2 or fb > 36:
        return None
    # strip any base prefix like 0x
    s = re.sub(r"^0[box]", "", s)
    try:
        n = int(s, fb)
    except ValueError:
        return None
    out = _to_base(n, tb)
    if tb == 16 and "hex" in tl and "0x" in task:
        out = "0x" + out
    return out


def _try_bits(task):
    tl = task.lower()
    m = re.search(r"how many\s+(?:1|one)\s*bits.*?number\s+(\d+)", tl)
    if not m:
        m = re.search(r"(?:1|one)\s*bits?\s+(?:are\s+)?(?:in|of|set)\s+(?:the\s+)?(?:binary\s+representation\s+of\s+)?(?:the\s+)?number\s+(\d+)", tl)
    if not m:
        m = re.search(r"count\s+of\s+1s\s+in\s+(?:the\s+)?(?:binary\s+representation\s+of\s+)?(\d+)", tl)
    if not m:
        return None
    return bin(int(m.group(1))).count("1")


def _try_dice(task):
    tl = task.lower()
    if not re.search(r"\bodds\b|\bprobability\b|\bchance\b", tl):
        return None
    # Remove parenthetical asides so the '1d6' style example is not counted as a die.
    cleaned = re.sub(r"\([^)]*\)", " ", tl)
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", cleaned)
    if not dice:
        return None
    if re.search(r"or\s+(?:higher|more|greater)|at\s+least|or\s+above", tl):
        cmp = lambda t, x: t >= x
    elif re.search(r"or\s+(?:less|lower|smaller)|at\s+most|or\s+below|or\s+under", tl):
        cmp = lambda t, x: t <= x
    elif "exactly" in tl:
        cmp = lambda t, x: t == x
    else:
        return None
    m = re.search(r"(?:rolling|roll|sum\s+of)\s+(?:exactly\s+)?(\d+)", tl)
    if not m:
        return None
    target = int(m.group(1))
    dist = {0: 1}
    for k, s in dice:
        k, s = int(k), int(s)
        if k < 1 or s < 1:
            return None
        for _ in range(min(k, 10)):
            nd = {}
            for t, c in dist.items():
                for v in range(1, s + 1):
                    nd[t + v] = nd.get(t + v, 0) + c
            dist = nd
    total = sum(dist.values())
    hit = sum(c for t, c in dist.items() if cmp(t, target))
    if total == 0:
        return None
    g = math.gcd(hit, total)
    return "%d/%d" % (hit // g, total // g)


def _try_reverse(task):
    m = re.search(r"spell\s+(?:the\s+word\s+)?[\"']?([a-z\-]+)[\"']?\s+backwards?", task, re.I)
    if not m:
        m = re.search(r"write\s+[\"']?([a-z\-]+)[\"']?\s+backwards?", task, re.I)
    if not m:
        return None
    return m.group(1)[::-1]


def _try_digitsum(task):
    tl = task.lower()
    m = re.search(r"(?:sum\s+of\s+(?:the\s+)?digits\s+(?:of|in)|digit\s+sum\s+of)\s+(?:the\s+)?(?:number\s+)?(\d+)", tl)
    if not m:
        return None
    n = m.group(1)
    if "repeated" in tl or "digital root" in tl or "until" in tl:
        while len(n) > 1:
            n = str(sum(int(c) for c in n))
        return str(n)
    return str(sum(int(c) for c in n))


def _try_combinatorics(task):
    tl = task.lower()
    m = re.search(r"(\d+)\s*choose\s*(\d+)", tl)
    if m:
        n, k = int(m.group(1)), int(m.group(2))
        if 0 <= k <= n <= 10000:
            return str(math.comb(n, k))
    m = re.search(r"how\s+many\s+ways\s+(?:are\s+there\s+)?to\s+(?:choose|select|pick)\s+(\d+)\b.*?\bfrom\s+(\d+)", tl)
    if m:
        k, n = int(m.group(1)), int(m.group(2))
        if 0 <= k <= n <= 10000:
            return str(math.comb(n, k))
    m = re.search(r"permutations\s+of\s+(\d+)\s*(?:distinct\s+)?(?:items|objects|things|elements|letters|people)?\s*(?:taken|chosen|selected)?\s*(\d+)?", tl)
    if m:
        n = int(m.group(1))
        k = int(m.group(2)) if m.group(2) else n
        if k <= n <= 1000:
            v = 1
            for i in range(n, n - k, -1):
                v *= i
            return str(v)
    m = re.search(r"how\s+many\s+(?:different\s+)?(?:ways|orders|arrangements|permutations)\s+(?:are\s+there\s+)?(?:to\s+)?(?:arrange|order|line\s+up|permute)\s+(\d+)", tl)
    if m:
        n = int(m.group(1))
        if n <= 1000:
            return str(math.factorial(n))
    m = re.search(r"factorial\s+of\s+(?:the\s+)?(?:number\s+)?(\d+)", tl)
    if m and int(m.group(1)) <= 2000:
        return str(math.factorial(int(m.group(1))))
    return None


_DATE_FORMATS = ["%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%Y-%m-%d",
                 "%m/%d/%Y", "%B %d %Y", "%b %d %Y", "%d.%m.%Y"]


def _parse_date(s):
    s = s.strip().rstrip(".,").strip()
    for f in _DATE_FORMATS:
        try:
            return datetime.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def _try_dates(task):
    tl = task.lower()
    if "day of the week" in tl or ("what day" in tl and "week" in tl):
        m = re.search(r"(?:was|is|will)\s+(?:it\s+be\s+|the\s+day\s+of\s+the\s+week\s+(?:of|for)?)\s*(.+?)(?:\?|$|,)", tl)
        if m:
            d = _parse_date(m.group(1))
            if d:
                return d.strftime("%A")
    if "day" in tl and ("between" in tl or "from" in tl):
        m = re.search(r"between\s+(.+?)\s+and\s+(.+?)(?:\?|$|,)", tl)
        if m:
            d1, d2 = _parse_date(m.group(1)), _parse_date(m.group(2))
            if d1 and d2:
                return str(abs((d2 - d1).days))
    return None


def _unit_factor(name):
    n = name.lower().rstrip(".,")
    table = {
        "mm": 0.001, "millimeter": 0.001, "millimeters": 0.001,
        "cm": 0.01, "centimeter": 0.01, "centimeters": 0.01,
        "m": 1.0, "meter": 1.0, "meters": 1.0,
        "km": 1000.0, "kilometer": 1000.0, "kilometers": 1000.0,
        "inch": 0.0254, "inches": 0.0254, "in": 0.0254,
        "foot": 0.3048, "feet": 0.3048, "ft": 0.3048,
        "yard": 0.9144, "yards": 0.9144, "yd": 0.9144,
        "mile": 1609.344, "miles": 1609.344,
        "mg": 1e-6, "milligram": 1e-6, "milligrams": 1e-6,
        "g": 0.001, "gram": 0.001, "grams": 0.001,
        "kg": 1.0, "kilogram": 1.0, "kilograms": 1.0,
        "ounce": 0.028349523125, "ounces": 0.028349523125, "oz": 0.028349523125,
        "pound": 0.45359237, "pounds": 0.45359237, "lb": 0.45359237, "lbs": 0.45359237,
        "second": 1.0, "seconds": 1.0, "sec": 1.0, "s": 1.0,
        "minute": 60.0, "minutes": 60.0, "min": 60.0,
        "hour": 3600.0, "hours": 3600.0, "h": 3600.0,
        "day": 86400.0, "days": 86400.0,
        "week": 604800.0, "weeks": 604800.0,
        "milliliter": 0.001, "milliliters": 0.001, "ml": 0.001,
        "liter": 1.0, "liters": 1.0, "l": 1.0,
        "gallon": 3.785411784, "gallons": 3.785411784,
        "quart": 0.946352946, "quarts": 0.946352946,
        "cup": 0.2365882365, "cups": 0.2365882365,
    }
    return table.get(n)


def _try_units(task):
    tl = task.lower()
    m = re.search(r"how\s+many\s+([a-z]+)\s+(?:are\s+there\s+)?in\s+([\d.,]+)\s*([a-z]+)", tl)
    if m:
        to, val, frm = m.group(1), m.group(2).replace(",", ""), m.group(3)
        f1, f2 = _unit_factor(frm), _unit_factor(to)
        if f1 and f2:
            return _fmt_num(float(val) * f1 / f2)
    m = re.search(r"convert\s+([\d.,]+)\s*([a-z]+)\s+(?:to|into)\s+([a-z]+)", tl)
    if m:
        val, frm, to = m.group(1).replace(",", ""), m.group(2), m.group(3)
        f1, f2 = _unit_factor(frm), _unit_factor(to)
        if f1 and f2:
            return _fmt_num(float(val) * f1 / f2)
    return None


def _try_gcd_lcm(task):
    tl = task.lower()
    m = re.search(r"(?:greatest\s+common\s+divisor|gcd|highest\s+common\s+factor|hcf)\s+of\s+([\d,\sand]+?)(?:\?|$)", tl)
    if m:
        nums = [int(x) for x in re.findall(r"\d+", m.group(1))]
        if len(nums) >= 2:
            g = nums[0]
            for n in nums[1:]:
                g = math.gcd(g, n)
            return str(g)
    m = re.search(r"(?:least\s+common\s+multiple|lcm)\s+of\s+([\d,\sand]+?)(?:\?|$)", tl)
    if m:
        nums = [int(x) for x in re.findall(r"\d+", m.group(1))]
        if len(nums) >= 2:
            l = nums[0]
            for n in nums[1:]:
                l = l * n // math.gcd(l, n)
            return str(l)
    return None


def _try_percent(task):
    tl = task.lower()
    m = re.search(r"what\s+is\s+([\d.]+)\s*%\s+of\s+([\d.,]+)", tl)
    if m:
        return _fmt_num(float(m.group(1)) / 100.0 * float(m.group(2).replace(",", "")))
    return None


def _try_wordprob(task, env):
    """Word problem: have the small model translate it to one arithmetic expression."""
    tl = task.lower()
    if not re.search(r"how many|how much|total|combined", tl):
        return None
    if len(re.findall(r"\d+(?:\.\d+)?", task)) < 2:
        return None
    prompt = (
        "Translate this word problem into a single Python arithmetic expression "
        "(only numbers, + - * / ** ( ) and spaces) that computes the final answer.\n\n"
        "Task: " + task[:1200] + "\n\nReply with only the expression, nothing else."
    )
    r = env.small(prompt, temperature=0.0, max_tokens=100)
    expr = r.strip().strip("`").strip().rstrip(".").strip()
    expr = expr.replace("^", "**")
    if not re.fullmatch(r"[\d.+\-*/() \t**]+", expr) or not re.search(r"\d", expr):
        return None
    try:
        v = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return _fmt_num(v)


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
    for handler in (_try_eval, _try_base, _try_bits, _try_dice, _try_reverse,
                    _try_digitsum, _try_combinatorics, _try_dates, _try_units,
                    _try_gcd_lcm, _try_percent):
        try:
            r = handler(task)
        except Exception:
            r = None
        if r is not None:
            return str(r)
    try:
        r = _try_wordprob(task, env)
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
        "Keep the deterministic handlers (_try_eval, _try_base, _try_bits, _try_dice, and the other _try_* handlers) and add more handlers for other "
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
