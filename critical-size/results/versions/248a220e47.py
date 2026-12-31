
"""Version 2: deterministic handlers for many task families, then LLM-written
Python programs, then a direct LLM answer as last resort."""

import re
import math
import datetime
import itertools
from fractions import Fraction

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


LEGS = {
    "beetle": 6, "ant": 6, "bee": 6, "fly": 6, "butterfly": 6, "spider": 8,
    "scorpion": 8, "crab": 8, "centipede": 100, "millipede": 1000,
    "lion": 4, "tiger": 4, "dog": 4, "cat": 4, "cow": 4, "horse": 4,
    "elephant": 4, "bear": 4, "wolf": 4, "fox": 4, "rabbit": 4, "mouse": 4,
    "goat": 4, "sheep": 4, "pig": 4, "deer": 4, "zebra": 4, "giraffe": 4,
    "frog": 4, "turtle": 4, "camel": 4, "donkey": 4, "leopard": 4,
    "bird": 2, "chicken": 2, "duck": 2, "penguin": 2, "human": 2,
    "person": 2, "monkey": 2, "ape": 2, "kangaroo": 2, "ostrich": 2,
    "snake": 0, "fish": 0, "worm": 0, "snail": 0,
}


def _try_legs(task):
    """'How many legs ... 5 beetles, 10 lions, 2 dogs?'"""
    tl = task.lower()
    if "legs" not in tl:
        return None
    total = 0
    found = False
    for m in re.finditer(r"(\d+)\s+([a-z]+)", tl):
        n = int(m.group(1))
        word = m.group(2)
        if word in LEGS:
            total += n * LEGS[word]
            found = True
        elif word.endswith("s") and word[:-1] in LEGS:
            total += n * LEGS[word[:-1]]
            found = True
    if not found:
        return None
    return str(total)


def _try_each(task):
    """Word problems like: several 'N for a X' items, times 'for each of her M ...'."""
    tl = task.lower()
    if "for each" not in tl and "for every" not in tl:
        return None
    items = [int(x) for x in re.findall(r"(\d+)\s*(?:skeins?|balls?|cans?|boxes?|liters?|litres?|grams?|pounds?|dollars?|pages?|cups?|pieces?|sheets?|sticks?|bottles?|eggs?|yards?|meters?|metres?)?\s*(?:of\s+\w+\s+)?for\s+(?:a|an|one|each)\b", tl)]
    if len(items) < 2:
        return None
    m = re.search(r"each of\s+(?:her|his|their|the)?\s*(\d+)", tl)
    if not m:
        m = re.search(r"for\s+(?:her|his|their|the)\s+(\d+)\s+\w+", tl)
    if not m:
        return None
    per = int(m.group(1))
    return str(sum(items) * per)


def _try_caesar(task):
    """Caesar/ROT cipher decryption: try all shifts, pick most English-looking."""
    tl = task.lower()
    if "caesar" not in tl and "cipher" not in tl and "rot13" not in tl and "rot-13" not in tl:
        return None
    m = re.search(r"(?:cipher(?:ed)?\s*text|ciphertext|text)\s*[:\-]?\s*([A-Z][A-Z\s,.'\-!?]+?)(?:\.|$| Provide| How| What)", task)
    if not m:
        cands = re.findall(r"[A-Z][A-Z\s,.'\-!?]{10,}", task)
        if not cands:
            return None
        text = max(cands, key=len)
    else:
        text = m.group(1)
    text = text.strip()
    if not re.search(r"[A-Z]{3,}", text):
        return None
    common = {"the", "and", "was", "is", "in", "of", "to", "it", "that", "a",
              "for", "on", "with", "as", "at", "by", "he", "she", "they", "we",
              "year", "next", "this", "from", "had", "not", "but", "his", "her"}
    best, best_score = None, -1
    for shift in range(26):
        out = []
        for ch in text:
            if "A" <= ch <= "Z":
                out.append(chr((ord(ch) - 65 - shift) % 26 + 65))
            elif "a" <= ch <= "z":
                out.append(chr((ord(ch) - 97 - shift) % 26 + 97))
            else:
                out.append(ch)
        cand = "".join(out)
        words = re.findall(r"[a-zA-Z]+", cand.lower())
        score = sum(1 for w in words if w in common) * 10 + len(words)
        if shift == 0:
            score -= 5
        if score > best_score:
            best, best_score = cand, score
    return best


def _try_reverse(task):
    m = re.search(r"[Rr]everse\s+(?:this|the)\s+(?:list|order)\s+of\s+(?:words|items|names)?\s*:?\s*(.+)", task)
    if not m:
        return None
    items = [s.strip() for s in m.group(1).split(",") if s.strip()]
    if len(items) < 2:
        return None
    return ", ".join(reversed(items))


def _try_digit_sum(task):
    tl = task.lower()
    m = re.search(r"sum\s+of\s+(?:the\s+)?digits\s+(?:of|in)\s+(\d+)", tl)
    if m:
        return str(sum(int(d) for d in m.group(1)))
    m = re.search(r"digital\s+root\s+of\s+(\d+)", tl)
    if m:
        n = sum(int(d) for d in m.group(1))
        return str((n - 1) % 9 + 1)
    return None


UNITS = {
    "mm": 0.001, "millimeter": 0.001, "millimeters": 0.001, "millimetres": 0.001,
    "cm": 0.01, "centimeter": 0.01, "centimeters": 0.01, "centimetres": 0.01,
    "m": 1.0, "meter": 1.0, "meters": 1.0, "metre": 1.0, "metres": 1.0,
    "km": 1000.0, "kilometer": 1000.0, "kilometers": 1000.0, "kilometres": 1000.0,
    "inch": 0.0254, "inches": 0.0254, "in": 0.0254,
    "foot": 0.3048, "feet": 0.3048, "ft": 0.3048,
    "yard": 0.9144, "yards": 0.9144, "yd": 0.9144,
    "mile": 1609.344, "miles": 1609.344, "mi": 1609.344,
    "mg": 1e-6, "milligram": 1e-6, "milligrams": 1e-6,
    "g": 0.001, "gram": 0.001, "grams": 0.001,
    "kg": 1.0, "kilogram": 1.0, "kilograms": 1.0,
    "tonne": 1000.0, "tonnes": 1000.0, "ton": 907.18474, "tons": 907.18474,
    "oz": 0.028349523125, "ounce": 0.028349523125, "ounces": 0.028349523125,
    "lb": 0.45359237, "lbs": 0.45359237, "pound": 0.45359237, "pounds": 0.45359237,
    "ms": 0.001, "millisecond": 0.001, "milliseconds": 0.001,
    "second": 1.0, "seconds": 1.0, "s": 1.0, "sec": 1.0, "secs": 1.0,
    "minute": 60.0, "minutes": 60.0, "min": 60.0, "mins": 60.0,
    "hour": 3600.0, "hours": 3600.0, "h": 3600.0, "hr": 3600.0, "hrs": 3600.0,
    "day": 86400.0, "days": 86400.0,
    "week": 604800.0, "weeks": 604800.0,
    "ml": 0.001, "milliliter": 0.001, "milliliters": 0.001, "millilitres": 0.001,
    "l": 1.0, "liter": 1.0, "liters": 1.0, "litre": 1.0, "litres": 1.0,
    "gallon": 3.785411784, "gallons": 3.785411784,
}


def _try_units(task):
    tl = task.lower()
    m = re.search(r"convert\s+([\d.,]+)\s*([a-z]+)\s+to\s+([a-z]+)", tl)
    if not m:
        m = re.search(r"how\s+many\s+([a-z]+?)s?\s+(?:are\s+)?(?:there\s+)?in\s+([\d.,]+)\s*([a-z]+)", tl)
        if m:
            m = (re.match("", ""), m.group(2), m.group(3), m.group(1)) and re.match(r"x", "x")  # placeholder
            return None
        return None
    val = m.group(1).replace(",", "")
    try:
        x = float(val)
    except ValueError:
        return None
    u1, u2 = m.group(2), m.group(3)
    if u1 not in UNITS or u2 not in UNITS:
        return None
    r = x * UNITS[u1] / UNITS[u2]
    if abs(r - round(r)) < 1e-9:
        return str(int(round(r)))
    return ("%.6f" % r).rstrip("0").rstrip(".")


def _try_combi(task):
    tl = task.lower()
    m = re.search(r"(\d+)\s*choose\s*(\d+)", tl)
    if not m:
        m = re.search(r"choose\s+(\d+)\s+(?:items?\s+)?from\s+(\d+)", tl)
        if m:
            k, n = int(m.group(1)), int(m.group(2))
            if 0 <= k <= n:
                return str(math.comb(n, k))
            return None
        m = re.search(r"(\d+)\s+(?:items?|objects?|things|people|students)\s+.*?(?:choose|select|pick)\s+(\d+)", tl)
        if m:
            n, k = int(m.group(1)), int(m.group(2))
            if 0 <= k <= n:
                return str(math.comb(n, k))
            return None
        return None
    n, k = int(m.group(1)), int(m.group(2))
    if k > n:
        return "0"
    return str(math.comb(n, k))


def _try_perm(task):
    tl = task.lower()
    m = re.search(r"permutations?\s+of\s+the\s+(?:word|name)\s+([A-Za-z]+)", tl)
    if m:
        w = m.group(1).lower()
        n = len(w)
        counts = {}
        for c in w:
            counts[c] = counts.get(c, 0) + 1
        r = math.factorial(n)
        for c in counts.values():
            r //= math.factorial(c)
        return str(r)
    m = re.search(r"arrange\s+(\d+)\s+(?:distinct\s+)?(?:items?|objects?|books?|people|things)", tl)
    if m and "all" in tl:
        return str(math.factorial(int(m.group(1))))
    m = re.search(r"how\s+many\s+ways.*?arrange\s+(\d+)\s+.*?in\s+(\d+)", tl)
    if m:
        n, k = int(m.group(1)), int(m.group(2))
        if k <= n:
            return str(math.perm(n, k))
        return "0"
    return None


DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%B %d, %Y", "%d %B %Y",
                "%b %d, %Y", "%d %b %Y", "%Y/%m/%d", "%d-%m-%Y", "%m-%d-%Y"]


def _parse_date(s):
    s = s.strip().rstrip("?.,")
    for f in DATE_FORMATS:
        try:
            return datetime.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def _try_dates(task):
    tl = task.lower()
    m = re.search(r"what\s+day\s+of\s+the\s+week\s+(?:was|is|will\s+be)\s+(.+)", task)
    if m:
        d = _parse_date(m.group(1))
        if d:
            return d.strftime("%A")
        return None
    m = re.search(r"days\s+(?:are\s+)?between\s+(.+?)\s+and\s+(.+)", task)
    if m:
        d1, d2 = _parse_date(m.group(1)), _parse_date(m.group(2))
        if d1 and d2:
            return str(abs((d2 - d1).days))
        return None
    m = re.search(r"(?:date\s+)?(\d{4}-\d{2}-\d{2})", task)
    if m and ("weekday" in tl or "day of the week" in tl):
        d = _parse_date(m.group(1))
        if d:
            return d.strftime("%A")
    return None


def _try_gcd(task):
    tl = task.lower()
    m = re.search(r"(?:gcd|greatest\s+common\s+(?:divisor|factor))\s+of\s+(\d+)\s+and\s+(\d+)", tl)
    if m:
        return str(math.gcd(int(m.group(1)), int(m.group(2))))
    m = re.search(r"(?:lcm|least\s+common\s+multiple)\s+of\s+(\d+)\s+and\s+(\d+)", tl)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return str(a * b // math.gcd(a, b))
    return None


def _try_percent(task):
    tl = task.lower()
    m = re.search(r"what\s+is\s+([\d.]+)\s*%\s*of\s+([\d.,]+)", tl)
    if m:
        p, x = float(m.group(1)), float(m.group(2).replace(",", ""))
        r = p * x / 100.0
        if abs(r - round(r)) < 1e-9:
            return str(int(round(r)))
        return ("%.4f" % r).rstrip("0").rstrip(".")
    return None


def _try_prime(task):
    tl = task.lower()
    m = re.search(r"is\s+(\d+)\s+(?:a\s+)?prime", tl)
    if m:
        n = int(m.group(1))
        if n < 2:
            return "no"
        r = math.isqrt(n)
        for i in range(2, r + 1):
            if n % i == 0:
                return "no"
        return "yes"
    return None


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
    for handler in (_try_eval, _try_base, _try_bits, _try_dice, _try_legs,
                    _try_each, _try_caesar, _try_reverse, _try_digit_sum,
                    _try_units, _try_combi, _try_perm, _try_dates, _try_gcd,
                    _try_percent, _try_prime):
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
