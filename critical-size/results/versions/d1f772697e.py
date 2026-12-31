
"""Version 2: deterministic handlers for many task families, then LLM-written
Python programs, then a direct LLM answer as last resort."""

import re
import math
import datetime
import itertools
import calendar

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


# ---------------- new handlers ----------------

def _try_reverse(task):
    """Spell-a-word-backward tasks."""
    tl = task.lower()
    if "backward" not in tl and "reverse" not in tl:
        return None
    m = re.search(r":\s*([A-Za-z]+)\s*\.?\s*$", task.strip())
    if not m:
        m = re.search(r"(?:backward|reverse[d]?)\s*[:\-]?\s*([A-Za-z]+)", task, re.I)
    if not m:
        return None
    w = m.group(1)
    if len(w) < 2 or w.lower() in ("backward", "backwards", "reverse"):
        return None
    return w[::-1]


_LEGS = {
    "bee": 6, "bees": 6, "cricket": 6, "crickets": 6, "spider": 8, "spiders": 8,
    "leech": 0, "leechs": 0, "leeches": 0, "shrimp": 10, "shrimps": 10,
    "lobster": 10, "lobsters": 10, "wasp": 6, "wasps": 6, "starfish": 5,
    "starfishs": 5, "starfishes": 5, "ant": 6, "ants": 6, "fly": 6, "flies": 6,
    "beetle": 6, "beetles": 6, "mosquito": 6, "mosquitoes": 6, "butterfly": 6,
    "butterflies": 6, "moth": 6, "moths": 6, "dragonfly": 6, "dragonflies": 6,
    "grasshopper": 6, "grasshoppers": 6, "worm": 0, "worms": 0, "snake": 0,
    "snakes": 0, "fish": 0, "dog": 4, "dogs": 4, "cat": 4, "cats": 4,
    "horse": 4, "horses": 4, "cow": 4, "cows": 4, "pig": 4, "pigs": 4,
    "sheep": 4, "goat": 4, "goats": 4, "mouse": 4, "mice": 4, "rat": 4,
    "human": 2, "humans": 2, "person": 2, "people": 2, "chicken": 2,
    "chickens": 2, "bird": 2, "birds": 2, "duck": 2, "ducks": 2, "crab": 10,
    "crabs": 10, "octopus": 8, "octopuses": 8, "centipede": 100,
    "millipede": 1000, "insect": 6, "insects": 6,
}


def _try_legs(task):
    tl = task.lower()
    if "leg" not in tl:
        return None
    pairs = re.findall(r"(\d+)\s+([a-z]+?)(?:s)?\s*(?:,|and|\?|$)", tl)
    pairs = re.findall(r"(\d+)\s+([a-z]+)", tl)
    total = 0
    found = False
    for n, name in pairs:
        if name in _LEGS:
            total += int(n) * _LEGS[name]
            found = True
    if not found:
        return None
    return str(total)


_MALE = {"andrew", "henry", "david", "william", "john", "james", "peter", "paul",
         "mark", "tom", "thomas", "michael", "robert", "richard", "george",
         "charles", "joseph", "daniel", "matthew", "jack", "sam", "samuel",
         "ben", "benjamin", "alex", "alexander", "luke", "jake", "leo", "max",
         "oliver", "harry", "noah", "adam", "ryan", "simon", "steve", "steven",
         "brian", "kevin", "eric", "josh", "joshua", "aaron", "ian", "evan",
         "river"}
_FEMALE = {"mary", "chloe", "barbara", "matilda", "alice", "emma", "olivia",
           "sophie", "sophia", "charlotte", "amelia", "isla", "ella", "grace",
           "ruby", "jane", "anna", "anne", "sarah", "laura", "hannah", "helen",
           "clara", "claire", "lily", "lucy", "mia", "eva", "nina", "rosa",
           "rose", "daisy", "ivy", "freda", "linda", "susan", "karen", "nancy",
           "carol", "ruth", "julia", "julie", "maria", "anna", "tina", "nina"}


def _gender(name):
    n = name.strip().lower()
    if n in _MALE:
        return "m"
    if n in _FEMALE:
        return "f"
    if n.endswith(("a", "e", "ah", "ina", "ette", "elle")):
        return "f"
    return None


def _child_word(name):
    g = _gender(name)
    if g == "m":
        return "son"
    if g == "f":
        return "daughter"
    return "child"


def _parent_word(name):
    g = _gender(name)
    if g == "m":
        return "father"
    if g == "f":
        return "mother"
    return "parent"


def _try_family(task):
    """Simple family-relation questions built from 'X is married to Y' /
    'they have children called A and B' statements."""
    tl = task.lower()
    if "related" not in tl:
        return None
    parents = []          # list of (parent1, parent2, [children])
    spouse = {}
    text = task.replace("\n", " ")
    cur_couple = None
    for sent in re.split(r"[.\n]", text):
        sent = sent.strip()
        if not sent:
            continue
        m = re.search(r"([A-Z][a-z]+)\s+is\s+married\s+to\s+([A-Z][a-z]+)", sent)
        if m:
            a, b = m.group(1), m.group(2)
            spouse[a] = b
            spouse[b] = a
            cur_couple = (a, b)
            continue
        m = re.search(r"[Tt]hey\s+have\s+(?:a\s+child|children)\s+(?:called|named)\s+(.+)", sent)
        if m and cur_couple:
            kids = re.findall(r"[A-Z][a-z]+", m.group(1))
            kids = [k for k in kids if k.lower() not in ("and",)]
            parents.append((cur_couple[0], cur_couple[1], kids))
    if not parents:
        return None
    m = re.search(r"[Hh]ow\s+is\s+([A-Z][a-z]+)\s+related\s+to\s+([A-Z][a-z]+)", task)
    if not m:
        return None
    x, y = m.group(1), m.group(2)
    if x == y:
        return "themselves"
    if spouse.get(x) == y:
        gx = _gender(x)
        if gx == "m":
            return "husband"
        if gx == "f":
            return "wife"
        return "spouse"
    for p1, p2, kids in parents:
        if x in kids and y in (p1, p2):
            return _child_word(x)
        if y in kids and x in (p1, p2):
            return _parent_word(x)
        if x in kids and y in kids and x != y:
            gx = _gender(x)
            if gx == "m":
                return "brother"
            if gx == "f":
                return "sister"
            return "sibling"
        # aunts/uncles via shared grandparents: skip complexity
    return None


def _try_digitsum(task):
    tl = task.lower()
    m = re.search(r"(?:sum of (?:the )?digits of|digit sum of)\s*(\d+)", tl)
    if not m:
        return None
    return str(sum(int(d) for d in m.group(1)))


def _try_countdigits(task):
    tl = task.lower()
    m = re.search(r"how many digits (?:are(?: there)? in|does)\s*(\d+)", tl)
    if not m:
        return None
    return str(len(m.group(1).lstrip("0")))


def _parse_date(s):
    s = s.strip().rstrip(".,?")
    fmts = ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%B %d, %Y", "%b %d, %Y",
            "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y", "%Y/%m/%d"]
    for f in fmts:
        try:
            return datetime.datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def _try_dates(task):
    tl = task.lower()
    # day of week
    m = re.search(r"(?:day of the week|what day)\b.*?(?:was|is|on)\s+([A-Za-z0-9, /-]+?)(?:\?|$)", task)
    if m and ("day of the week" in tl or re.search(r"what day", tl)):
        d = _parse_date(m.group(1))
        if d:
            return d.strftime("%A").lower() if d.strftime("%A").lower() in tl else d.strftime("%A")
    # days between
    m = re.search(r"how many days .*?between\s+(.+?)\s+and\s+(.+?)(?:\?|$)", task)
    if m:
        a, b = _parse_date(m.group(1)), _parse_date(m.group(2))
        if a and b:
            return str(abs((b - a).days))
    return None


_UNITS = {
    # length (base: meter)
    "mm": 0.001, "millimeter": 0.001, "millimeters": 0.001, "millimetres": 0.001,
    "cm": 0.01, "centimeter": 0.01, "centimeters": 0.01, "centimetres": 0.01,
    "m": 1.0, "meter": 1.0, "meters": 1.0, "metre": 1.0, "metres": 1.0,
    "km": 1000.0, "kilometer": 1000.0, "kilometers": 1000.0, "kilometres": 1000.0,
    "in": 0.0254, "inch": 0.0254, "inches": 0.0254,
    "ft": 0.3048, "foot": 0.3048, "feet": 0.3048,
    "yd": 0.9144, "yard": 0.9144, "yards": 0.9144,
    "mi": 1609.344, "mile": 1609.344, "miles": 1609.344,
    # mass (base: gram)
    "mg": 0.001, "milligram": 0.001, "milligrams": 0.001,
    "g": 1.0, "gram": 1.0, "grams": 1.0,
    "kg": 1000.0, "kilogram": 1000.0, "kilograms": 1000.0,
    "lb": 453.592, "lbs": 453.592, "pound": 453.592, "pounds": 453.592,
    "oz": 28.3495, "ounce": 28.3495, "ounces": 28.3495,
    "tonne": 1000000.0, "tonnes": 1000000.0,
    # time (base: second)
    "ms": 0.001, "millisecond": 0.001, "milliseconds": 0.001,
    "s": 1.0, "sec": 1.0, "second": 1.0, "seconds": 1.0,
    "min": 60.0, "minute": 60.0, "minutes": 60.0,
    "h": 3600.0, "hr": 3600.0, "hour": 3600.0, "hours": 3600.0,
    "day": 86400.0, "days": 86400.0, "week": 604800.0, "weeks": 604800.0,
}


def _try_units(task):
    tl = task.lower()
    if not re.search(r"convert|how many|equals", tl):
        return None
    m = re.search(r"(-?[\d.]+)\s*([a-z]+)\s*(?:to|into|in)\s+([a-z]+)", tl)
    if not m:
        return None
    v, a, b = m.group(1), m.group(2), m.group(3)
    if a not in _UNITS or b not in _UNITS:
        return None
    r = float(v) * _UNITS[a] / _UNITS[b]
    if r == int(r):
        return str(int(r))
    s = ("%.6f" % r).rstrip("0").rstrip(".")
    return s


def _try_comb(task):
    tl = task.lower()
    if "how many" not in tl:
        return None
    m = re.search(r"(\d+)\s*choose\s*(\d+)", tl)
    if not m:
        m = re.search(r"choose\s+(\d+)\b.*?from\s+(?:a\s+)?(?:set\s+of\s+)?(\d+)", tl)
        if m:
            m = (m.group(2), m.group(1))
    if m:
        n, k = int(m[0]), int(m[1])
        if "perm" in tl or "order" in tl or "arrange" in tl:
            if k > n:
                return "0"
            return str(math.factorial(n) // math.factorial(n - k))
        if k > n:
            return "0"
        return str(math.comb(n, k))
    m = re.search(r"arrange\s+(\d+)\s+(?:distinct\s+)?(?:items|objects|books|people|letters|things)", tl)
    if m:
        return str(math.factorial(int(m.group(1))))
    m = re.search(r"factorial of\s+(\d+)", tl)
    if m:
        return str(math.factorial(int(m.group(1))))
    m = re.search(r"(\d+)\s*!\s*(?:\?|$|equals)", tl)
    if m:
        return str(math.factorial(int(m.group(1))))
    return None


def _try_primes(task):
    tl = task.lower()
    m = re.search(r"is\s+(\d+)\s+(?:a\s+)?prime", tl)
    if m:
        n = int(m.group(1))
        if n < 2:
            return "no"
        for i in range(2, min(int(math.isqrt(n)) + 1, 100000)):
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
    for handler in (_try_eval, _try_base, _try_bits, _try_dice, _try_reverse,
                    _try_legs, _try_family, _try_digitsum, _try_countdigits,
                    _try_dates, _try_units, _try_comb, _try_primes):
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
