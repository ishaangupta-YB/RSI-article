
"""Version 2: more deterministic handlers (base conversion, dice fix, kinship,
unit conversion, combinatorics, dates, digit sums, sorting/reversal), then
LLM-written Python programs, then a direct LLM answer as last resort."""

import re
import math
import itertools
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


_BASE_WORDS = {"binary": 2, "bin": 2, "octal": 8, "oct": 8, "decimal": 10, "dec": 10,
               "hexadecimal": 16, "hex": 16}


def _target_base(word):
    w = word.lower().strip()
    if w in _BASE_WORDS:
        return _BASE_WORDS[w]
    m = re.fullmatch(r"base[-\s]?(\d+)", w)
    if m:
        return int(m.group(1))
    return None


def _try_base(task):
    tl = task.lower()
    m = re.search(r"base[-\s]?(\d+)\s*(?:number|numeral)?\s+([0-9a-z]+)\s+to\s+([0-9a-z]+|binary|octal|hex|hexadecimal|decimal)", tl)
    if not m:
        m = re.search(r"convert\s+([0-9a-z]+)\s+from\s+base[-\s]?(\d+)\s+to\s+([0-9a-z]+|binary|octal|hex|hexadecimal|decimal)", tl)
        if m:
            m = (m.group(2), m.group(1), m.group(3))
    if not m:
        m = re.search(r"convert\s+([0-9a-z]+)\s+to\s+([0-9a-z]+|binary|octal|hex|hexadecimal|decimal)", tl)
        if m and re.search(r"\bbase[-\s]?\d+\b", tl):
            fbm = re.search(r"base[-\s]?(\d+)", tl)
            m = (fbm.group(1), m.group(1), m.group(2))
    if not m:
        return None
    fb, s, tb = int(m.group(1)), m.group(2), _target_base(m.group(3))
    if tb is None or fb < 2 or fb > 36 or tb < 2 or tb > 36:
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
    # Only count dice listed before the question, so examples like "'1d6'" don't leak in.
    seg = re.split(r"what are the odds|what is the probability|odds of|probability of|chance of", tl)[0]
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", seg)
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
    m = re.search(r"rolling\s+(?:a\s+)?(?:sum\s+of\s+)?(?:exactly\s+)?(\d+)", tl)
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


# ---------------- kinship ----------------

_FEMALE = {"lucy", "karen", "mary", "susan", "sarah", "anna", "emma", "olivia", "alice",
           "jane", "julia", "clara", "nina", "rosa", "maria", "linda", "helen", "ruth",
           "diana", "grace", "jenny", "jennifer", "lisa", "nancy", "betty", "sophie",
           "ella", "chloe", "zoe", "mia", "ava", "isabella", "sophia", "charlotte",
           "amelia", "harper", "evelyn", "abigail", "emily", "elizabeth", "sofia",
           "brooke", "megan", "rachel", "hannah", "amber", "samantha", "gloria",
           "donna", "carol", "sharon", "michelle", "laura", "kim", "patricia"}


def _is_female(name):
    return name.lower() in _FEMALE


def _try_kinship(task):
    tl = task.lower()
    q = re.search(r"how is (\w+)\s+related to (\w+)", tl)
    if not q:
        return None
    a, b = q.group(1), q.group(2)
    spouse = {}
    parent = {}  # child -> set of parents

    def add_spouse(x, y):
        spouse.setdefault(x, set()).add(y)
        spouse.setdefault(y, set()).add(x)

    def add_child(c, p):
        parent.setdefault(c, set()).add(p)

    for s in re.split(r"[.\n]", tl):
        s = s.strip()
        m = re.search(r"\b(\w+) is married to (\w+)", s)
        if m:
            add_spouse(m.group(1), m.group(2))
        m = re.search(r"\b(\w+) and (\w+) have a child(?: called)? (\w+)", s)
        if m:
            add_child(m.group(3), m.group(1))
            add_child(m.group(3), m.group(2))
        m = re.search(r"\b(\w+) (?:has|have) a child(?: called)? (\w+)", s)
        if m:
            add_child(m.group(2), m.group(1))
        m = re.search(r"\b(\w+) is a child of (\w+)", s)
        if m:
            add_child(m.group(1), m.group(2))
        m = re.search(r"\b(\w+) is the (mother|father|son|daughter|brother|sister|husband|wife) of (\w+)", s)
        if m:
            who, rel, of = m.group(1), m.group(2), m.group(3)
            if rel == "mother": add_child(of, who)
            elif rel == "father": add_child(of, who)
            elif rel == "son": add_child(who, of)
            elif rel == "daughter": add_child(who, of)
            elif rel == "husband": add_spouse(who, of)
            elif rel == "wife": add_spouse(who, of)
            elif rel in ("brother", "sister"):
                pass  # handled via shared parents below

    def rel(x, y):
        if x == y:
            return "self"
        if y in spouse.get(x, ()):
            return "wife" if _is_female(y) else "husband"
        if x in spouse.get(y, ()):
            return "wife" if _is_female(x) else "husband"
        if y in parent.get(x, ()):  # y is a parent of x -> x is child of y
            return "daughter" if _is_female(x) else "son"
        if x in parent.get(y, ()):  # x is a parent of y
            return "mother" if _is_female(x) else "father"
        px = parent.get(x, set())
        py = parent.get(y, set())
        if px & py:
            return "sister" if _is_female(x) else "brother"
        for gp in px:
            if gp in py:
                return "granddaughter" if _is_female(x) else "grandson"
        for gp in py:
            if gp in px:
                return "grandmother" if _is_female(x) else "grandfather"
        return None

    r = rel(a, b)
    return r


# ---------------- word list manipulation ----------------

def _try_wordlist(task):
    tl = task.lower()
    m = re.search(r"reverse this list of words\s*:\s*(.+)", tl)
    if m:
        words = [w.strip(" .") for w in m.group(1).split(",")]
        return ", ".join(reversed(words))
    m = re.search(r"reverse (?:the|this) (?:list|sequence) (?:of words|of numbers)?\s*:\s*(.+)", tl)
    if m:
        words = [w.strip(" .") for w in m.group(1).split(",")]
        return ", ".join(reversed(words))
    m = re.search(r"(?:sort|alphabetize)\s+(?:this list of words|these words|the following words)\s*:\s*(.+)", tl)
    if m:
        words = [w.strip(" .") for w in m.group(1).split(",")]
        if re.search(r"descending|reverse alphabetical|z\s+to\s+a", tl):
            return ", ".join(sorted(words, reverse=True))
        return ", ".join(sorted(words))
    m = re.search(r"sort (?:these|the) (?:numbers|number list)\s*:\s*(.+)", tl)
    if m:
        nums = [float(w.strip(" .")) for w in m.group(1).split(",")]
        if all(n == int(n) for n in nums):
            nums = [int(n) for n in nums]
        if re.search(r"descending|largest to smallest|decreasing", tl):
            nums.reverse() if False else None
            nums = sorted(nums, reverse=True)
        else:
            nums = sorted(nums)
        return ", ".join(str(n) for n in nums)
    m = re.search(r"reverse (?:the|this) (?:string|word)\s*[\"']?([A-Za-z0-9]+)[\"']?", tl)
    if m:
        return m.group(1)[::-1]
    return None


# ---------------- digit sum ----------------

def _try_digit_sum(task):
    tl = task.lower()
    m = re.search(r"(?:digit sum|sum of (?:the )?digits) of\s+(\d+)", tl)
    if not m:
        m = re.search(r"add (?:up )?the digits of\s+(\d+)", tl)
    if not m:
        return None
    return sum(int(d) for d in m.group(1))


# ---------------- combinatorics ----------------

def _try_comb(task):
    tl = task.lower()
    m = re.search(r"how many ways.*?choose (\d+).*?from.*?(\d+)", tl) or \
        re.search(r"(\d+)\s*choose\s*(\d+)", tl) or \
        re.search(r"combin\w*\(?\s*(\d+)\s*,\s*(\d+)", tl)
    if m:
        n, k = int(m.group(2)), int(m.group(1))
        if "permutation" in tl or "order" in tl and "matters" in tl:
            return str(math.perm(n, k))
        return str(math.comb(n, k))
    m = re.search(r"how many (?:distinct )?permutations.*?(?:word|letters?)\s+[\"']?([a-z]+)[\"']?", tl)
    if m:
        w = m.group(1)
        num = math.factorial(len(w))
        from collections import Counter
        for c in Counter(w).values():
            num //= math.factorial(c)
        return str(num)
    m = re.search(r"how many (?:distinct )?permutations of\s+(\d+)\s+(?:distinct )?items?(?:\s+taken\s+(\d+))?", tl)
    if m:
        n = int(m.group(1))
        k = int(m.group(2)) if m.group(2) else n
        return str(math.perm(n, k))
    m = re.search(r"how many (?:different |distinct )?anagrams.*?[\"']?([a-z]+)[\"']?", tl)
    if m:
        w = m.group(1)
        num = math.factorial(len(w))
        from collections import Counter
        for c in Counter(w).values():
            num //= math.factorial(c)
        return str(num)
    m = re.search(r"(\d+)(?:\s*!| factorial)", tl)
    if m and "factorial" in tl:
        return str(math.factorial(int(m.group(1))))
    return None


# ---------------- dates ----------------

_DATE_FORMATS = ["%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%m/%d/%Y", "%Y-%m-%d",
                 "%d %B %Y", "%B %d,%Y"]


def _parse_date(s):
    s = s.strip().rstrip(".,")
    for f in _DATE_FORMATS:
        try:
            return datetime.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def _try_date(task):
    tl = task.lower()
    m = re.search(r"how many days (?:are there )?between (.+?) and (.+)", tl)
    if m:
        d1, d2 = _parse_date(m.group(1)), _parse_date(m.group(2))
        if d1 and d2:
            return str(abs((d2 - d1).days))
    m = re.search(r"what (?:day of the week|weekday) (?:was |is |will be )?(.+)", tl)
    if m:
        d = _parse_date(m.group(1))
        if d:
            return d.strftime("%A").lower()
    m = re.search(r"what date is (\d+) days? (?:after|from) (.+)", tl)
    if m:
        d = _parse_date(m.group(2))
        if d:
            return (d + datetime.timedelta(days=int(m.group(1)))).strftime("%Y-%m-%d")
    m = re.search(r"what date is (\d+) days? before (.+)", tl)
    if m:
        d = _parse_date(m.group(2))
        if d:
            return (d - datetime.timedelta(days=int(m.group(1)))).strftime("%Y-%m-%d")
    return None


# ---------------- unit conversion ----------------

# factor to base unit
_LEN = {"mm": 0.001, "millimeter": 0.001, "millimeters": 0.001, "cm": 0.01, "centimeter": 0.01,
        "centimeters": 0.01, "m": 1.0, "meter": 1.0, "meters": 1.0, "km": 1000.0,
        "kilometer": 1000.0, "kilometers": 1000.0, "in": 0.0254, "inch": 0.0254,
        "inches": 0.0254, "ft": 0.3048, "foot": 0.3048, "feet": 0.3048, "yd": 0.9144,
        "yard": 0.9144, "yards": 0.9144, "mi": 1609.344, "mile": 1609.344, "miles": 1609.344}
_MASS = {"mg": 0.001, "g": 1.0, "gram": 1.0, "grams": 1.0, "kg": 1000.0, "kilogram": 1000.0,
         "kilograms": 1000.0, "oz": 0.028349523125, "ounce": 0.028349523125,
         "ounces": 0.028349523125, "lb": 0.45359237, "lbs": 0.45359237,
         "pound": 0.45359237, "pounds": 0.45359237}
_VOL = {"ml": 0.001, "milliliter": 0.001, "milliliters": 0.001, "l": 1.0, "liter": 1.0,
        "liters": 1.0, "gallon": 3.785411784, "gallons": 3.785411784, "gal": 3.785411784}
_TABLES = [_LEN, _MASS, _VOL]


def _conv_fmt(x):
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    s = "%.6f" % x
    s = s.rstrip("0").rstrip(".")
    return s


def _try_convert(task):
    tl = task.lower()
    m = re.search(r"convert\s+(-?\d+(?:\.\d+)?)\s*(°?\s*[a-z°]+)\s+to\s+([a-z°]+)", tl)
    if not m:
        m = re.search(r"how many\s+([a-z]+)\s+(?:are\s+)?in\s+(-?\d+(?:\.\d+)?)\s+([a-z]+)", tl)
        if m:
            m = (m.group(0), m.group(2), m.group(1), m.group(3)) if False else None
    if not m:
        m = re.search(r"how many\s+([a-z]+)\s+(?:are there )?in\s+(-?\d+(?:\.\d+)?)\s+([a-z]+)", tl)
        if m:
            m = ("", m.group(2), m.group(3), m.group(1))
    if not m:
        return None
    val, src, dst = float(m.group(1)), m.group(2).strip("° "), m.group(3).strip("° ")
    # temperature
    temps = {"c": "c", "celsius": "c", "f": "f", "fahrenheit": "f", "k": "k", "kelvin": "k"}
    if src in temps and dst in temps:
        v = val
        if src == "f": v = (v - 32) * 5 / 9
        if src == "k": v = v - 273.15
        if dst == "f": v = v * 9 / 5 + 32
        if dst == "k": v = v + 273.15
        return _conv_fmt(v)
    for t in _TABLES:
        if src in t and dst in t:
            return _conv_fmt(val * t[src] / t[dst])
    return None


# ---------------- primes / gcd ----------------

def _is_prime(n):
    if n < 2:
        return False
    if n < 4:
        return True
    if n % 2 == 0:
        return False
    i = 3
    while i * i <= n:
        if n % i == 0:
            return False
        i += 2
    return True


def _try_number(task):
    tl = task.lower()
    m = re.search(r"is\s+(\d+)\s+(?:a\s+)?prime", tl)
    if m:
        return "yes" if _is_prime(int(m.group(1))) else "no"
    m = re.search(r"prime factor\w* of\s+(\d+)", tl)
    if m:
        n = int(m.group(1))
        out = []
        d = 2
        while d * d <= n:
            while n % d == 0:
                out.append(d)
                n //= d
            d += 1
        if n > 1:
            out.append(n)
        return ", ".join(str(x) for x in out)
    m = re.search(r"(\d+)(?:th|st|nd|rd)\s+prime", tl)
    if m:
        k = int(m.group(1))
        n, cnt = 1, 0
        while cnt < k:
            n += 1
            if _is_prime(n):
                cnt += 1
        return str(n)
    m = re.search(r"(?:greatest common divisor|gcd) of\s+(\d+)\s+and\s+(\d+)", tl)
    if m:
        return str(math.gcd(int(m.group(1)), int(m.group(2))))
    m = re.search(r"(?:least common multiple|lcm) of\s+(\d+)\s+and\s+(\d+)", tl)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return str(a * b // math.gcd(a, b))
    m = re.search(r"(\d+)(?:th|st|nd|rd)\s+(?:number in the )?fibonacci", tl)
    if m:
        k = int(m.group(1))
        a, b = 0, 1
        for _ in range(k - 1):
            a, b = b, a + b
        return str(a)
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
    for handler in (_try_eval, _try_base, _try_bits, _try_dice, _try_kinship,
                    _try_wordlist, _try_digit_sum, _try_comb, _try_date,
                    _try_convert, _try_number):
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
