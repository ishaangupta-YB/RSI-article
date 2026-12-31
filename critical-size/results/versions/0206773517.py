
"""Version 2: more deterministic handlers (Caesar, alternating swaps, digit sums,
combinatorics, dates, units, gcd/lcm, friend-graph puzzles, primes), fixed dice
parsing, then LLM-written Python programs, then a direct LLM answer."""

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
    # Only trust dice listed BEFORE the probability question, so that examples
    # like "'1d6' represents one roll..." in the explanation don't pollute.
    cut = re.split(r"\b(?:odds|probability|chance)\b", tl)[0]
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", cut)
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


_COMMON = set("the a an and or of to in is are was were be been it its that this these those for on with as at by from have has had not no but they them their there we our you your i he she his her all can will would could should may might must do does did if so than then when what which who whom how more most other some such only own same too very one two first last also into over under out up down about against between through during before after above below both few many own same".split())


def _caesar_shift(ct, s):
    out = []
    for c in ct:
        if "a" <= c <= "z":
            out.append(chr((ord(c) - 97 - s) % 26 + 97))
        elif "A" <= c <= "Z":
            out.append(chr((ord(c) - 65 - s) % 26 + 65))
        else:
            out.append(c)
    return "".join(out)


def _try_caesar(task):
    tl = task.lower()
    if "caesar" not in tl and "cipher" not in tl and "decrypt" not in tl:
        return None
    m = re.search(r"(?:cipher(?:ed)?\s*text|ciphertext|decrypt(?:\s+this)?(?:\s+caesar(?:\s+cipher)?\s+text)?)\s*:?\s*(.+)", task, re.I)
    if m:
        ct = m.group(1)
    else:
        runs = re.findall(r"[A-Z][A-Z\s,.'\-]{5,}", task)
        if not runs:
            return None
        ct = max(runs, key=len)
    ct = ct.strip().strip('"\'').rstrip(". ").strip()
    if not re.search(r"[A-Za-z]", ct):
        return None
    best, bestscore = None, -1
    for s in range(26):
        dec = _caesar_shift(ct, s)
        lw = re.findall(r"[a-z]+", dec.lower())
        score = sum(1 for w in lw if w in _COMMON)
        if score > bestscore:
            best, bestscore = dec, score
    if bestscore <= 0:
        return None
    return best.strip()


def _try_altswap(task):
    tl = task.lower()
    if "alternating" not in tl or "swap" not in tl:
        return None
    cands = re.findall(r"[01]{4,}", task)
    if not cands:
        return None
    s = max(cands, key=len)
    ones = s.count("1")
    zeros = len(s) - ones
    if abs(ones - zeros) > 1:
        return "-1"
    m0 = sum(1 for i, c in enumerate(s) if c != str(i % 2))   # pattern 0101...
    m1 = len(s) - m0                                          # pattern 1010...
    if ones == zeros:
        return str(min(m0, m1) // 2)
    if ones > zeros:
        return str(m1 // 2)
    return str(m0 // 2)


def _try_digitsum(task):
    tl = task.lower()
    m = re.search(r"(?:sum|digit\s*sum)\s+of\s+the\s+digits\s+(?:of|in)\s+([0-9][0-9,]*)", tl)
    if not m:
        m = re.search(r"digits?\s+sum\s+of\s+([0-9][0-9,]*)", tl)
    if not m:
        return None
    n = m.group(1).replace(",", "")
    total = sum(int(d) for d in n)
    if "digital root" in tl or "repeatedly" in tl:
        while total >= 10:
            total = sum(int(d) for d in str(total))
    return str(total)


def _try_comb(task):
    tl = task.lower()
    m = re.search(r"(\d+)\s*(?:choose|\bc\b)\s*(\d+)", tl)
    if m:
        return str(math.comb(int(m.group(1)), int(m.group(2))))
    m = re.search(r"factorial\s+of\s+(\d+)", tl)
    if m:
        return str(math.factorial(int(m.group(1))))
    if re.search(r"how many (?:distinct )?(?:ways|permutations|arrangements|anagrams)", tl):
        wm = re.search(r"(?:letters|characters)\s+(?:of|in)\s+(?:the\s+word\s+)?[\"']?([A-Za-z]+)[\"']?", tl)
        if wm:
            w = wm.group(1)
            counts = {}
            for c in w.lower():
                counts[c] = counts.get(c, 0) + 1
            denom = 1
            for v in counts.values():
                denom *= math.factorial(v)
            return str(math.factorial(len(w)) // denom)
        nums = re.findall(r"\d+", tl)
        if len(nums) >= 2:
            a, b = int(nums[0]), int(nums[1])
            if "permutation" in tl or "arrange" in tl or "order" in tl:
                if "ways" in tl or "how many" in tl:
                    return str(math.perm(max(a, b), min(a, b)))
            if "combination" in tl or "choose" in tl:
                return str(math.comb(max(a, b), min(a, b)))
    return None


_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}
for _abbr, _num in list(_MONTHS.items()):
    _MONTHS[_abbr[:3]] = _num


def _parse_date(s):
    s = s.strip()
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})", s)
    if m and m.group(1).lower() in _MONTHS:
        return datetime.date(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2)))
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\.?,?\s+(\d{4})", s)
    if m and m.group(2).lower() in _MONTHS:
        return datetime.date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))
    return None


def _try_date(task):
    tl = task.lower()
    dates = [_parse_date(p) for p in re.findall(
        r"(?:\d{4}-\d{1,2}-\d{1,2})|(?:[A-Za-z]+\s+\d{1,2},?\s+\d{4})|(?:\d{1,2}\s+[A-Za-z]+\.?,?\s+\d{4})", task)]
    dates = [d for d in dates if d]
    if not dates:
        return None
    if "day of the week" in tl or "what day was" in tl or "what weekday" in tl:
        return dates[0].strftime("%A")
    if len(dates) >= 2 and ("between" in tl or "difference" in tl or "from" in tl):
        d1, d2 = dates[0], dates[1]
        days = abs((d2 - d1).days)
        if "inclusive" in tl:
            days += 1
        return str(days)
    m = re.search(r"(\d+)\s+days?\s+(?:after|later than|from)", tl)
    if m and ("after" in tl or "later" in tl or "from" in tl):
        return (dates[0] + datetime.timedelta(days=int(m.group(1)))).isoformat()
    return None


_UNITS = {
    "mm": 0.001, "millimeter": 0.001, "millimeters": 0.001, "millimetres": 0.001,
    "cm": 0.01, "centimeter": 0.01, "centimeters": 0.01, "centimetres": 0.01,
    "m": 1.0, "meter": 1.0, "meters": 1.0, "metre": 1.0, "metres": 1.0,
    "km": 1000.0, "kilometer": 1000.0, "kilometers": 1000.0, "kilometre": 1000.0, "kilometres": 1000.0,
    "inch": 0.0254, "inches": 0.0254,
    "foot": 0.3048, "feet": 0.3048, "ft": 0.3048,
    "yard": 0.9144, "yards": 0.9144,
    "mile": 1609.344, "miles": 1609.344,
    "mg": 1e-6, "milligram": 1e-6, "milligrams": 1e-6,
    "g": 0.001, "gram": 0.001, "grams": 0.001,
    "kg": 1.0, "kilogram": 1.0, "kilograms": 1.0,
    "lb": 0.45359237, "lbs": 0.45359237, "pound": 0.45359237, "pounds": 0.45359237,
    "oz": 0.028349523125, "ounce": 0.028349523125, "ounces": 0.028349523125,
    "ms": 0.001, "millisecond": 0.001, "milliseconds": 0.001,
    "s": 1.0, "sec": 1.0, "second": 1.0, "seconds": 1.0,
    "min": 60.0, "minute": 60.0, "minutes": 60.0,
    "h": 3600.0, "hr": 3600.0, "hour": 3600.0, "hours": 3600.0,
    "day": 86400.0, "days": 86400.0,
    "week": 604800.0, "weeks": 604800.0,
}


def _numfmt(v):
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    s = "%.6f" % v
    s = s.rstrip("0").rstrip(".")
    return s


def _try_units(task):
    tl = task.lower()
    m = re.search(r"how many\s+([a-z]+)\s*(?:are\s+)?(?:there\s+)?in\s+([\d.,]+)\s*([a-z]+)", tl)
    if not m:
        m = re.search(r"convert\s+([\d.,]+)\s*([a-z]+)\s+to\s+([a-z]+)", tl)
        if m:
            m = re.match(r"", "") or re.search(r"x", "")  # keep groups aligned
            val, ua, ub = m and None, None, None
            val = float(m2.group(1)) if False else None
        # redo cleanly
        m2 = re.search(r"convert\s+([\d.,]+)\s*([a-z]+)\s+to\s+([a-z]+)", tl)
        if m2:
            val, ua, ub = float(m2.group(1).replace(",", "")), m2.group(2), m2.group(3)
            if ua in _UNITS and ub in _UNITS:
                return _numfmt(val * _UNITS[ua] / _UNITS[ub])
            if ua in ("celsius", "c") and ub in ("fahrenheit", "f"):
                return _numfmt(val * 9 / 5 + 32)
            if ua in ("fahrenheit", "f") and ub in ("celsius", "c"):
                return _numfmt((val - 32) * 5 / 9)
            if ua in ("celsius", "c") and ub == "k":
                return _numfmt(val + 273.15)
            if ua == "k" and ub in ("celsius", "c"):
                return _numfmt(val - 273.15)
        return None
    ub, val, ua = m.group(1), m.group(2).replace(",", ""), m.group(3)
    val = float(val)
    if ub in _UNITS and ua in _UNITS:
        return _numfmt(val * _UNITS[ua] / _UNITS[ub])
    return None


def _try_gcdlcm(task):
    tl = task.lower()
    m = re.search(r"(?:greatest common divisor|gcd|highest common factor|hcf)\s*(?:of)?\s*(\d+)\s*(?:and|,)\s*(\d+)", tl)
    if m:
        return str(math.gcd(int(m.group(1)), int(m.group(2))))
    m = re.search(r"(?:least common multiple|lcm)\s*(?:of)?\s*(\d+)\s*(?:and|,)\s*(\d+)", tl)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return str(a * b // math.gcd(a, b))
    return None


def _try_friends(task):
    tl = task.lower()
    m = re.search(r"(\d+)\s*male\s+friends?\s+and\s+(\d+)\s+female\s+friends?", tl)
    if not m:
        return None
    nm, nf = int(m.group(1)), int(m.group(2))
    q = re.search(r"how many\s+(male|female)\s+friends?\s+does\s+\w+,\s+an?\s+(male|female)\s+friend", tl)
    if not q:
        return None
    asked, who = q.group(1), q.group(2)
    if asked == who:
        return None  # asking about their own sex: ambiguous, let LLM handle
    # A friend of Jennifer knows Jennifer plus all of Jennifer's friends.
    if asked == "female":
        return str(nf + 1)   # Jennifer's female friends + Jennifer herself
    return str(nm + 1)       # Jennifer's male friends + Jennifer herself


def _try_prime(task):
    tl = task.lower()
    m = re.search(r"is\s+(\d+)\s+(?:a\s+)?prime", tl)
    if m:
        n = int(m.group(1))
        if n < 2:
            return "no"
        i = 2
        while i * i <= n:
            if n % i == 0:
                return "no"
            i += 1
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
    for handler in (_try_eval, _try_base, _try_bits, _try_dice, _try_caesar,
                    _try_altswap, _try_digitsum, _try_comb, _try_date,
                    _try_units, _try_gcdlcm, _try_friends, _try_prime):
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
