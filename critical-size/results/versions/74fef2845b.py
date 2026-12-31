
"""Version 2: deterministic handlers for many task families (arithmetic, bases,
bits, dice, family trees, alternating-string swaps, digit sums, dates, unit
conversion, combinatorics, primes, percentages), then LLM-written Python
programs, then a direct LLM answer as last resort."""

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
    if "hex" in tl or "hexadecimal" in tl:
        return "0x%x" % n
    if "binary" in tl and "string" not in tl:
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
    tl = task.lower()
    m = re.search(r"base[-\s]?(\d+)\s*(?:number|numeral)?\s*([0-9a-z]+)\s+to\s+base[-\s]?(\d+)", tl)
    if not m:
        m = re.search(r"convert\s+(\d+)\s+from\s+base[-\s]?(\d+)\s+to\s+base[-\s]?(\d+)", tl)
        if m:
            s, fb, tb = m.group(1), int(m.group(2)), int(m.group(3))
        else:
            return None
    else:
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
        m = re.search(r"how many\s+ones\s+(?:are\s+)?(?:there\s+)?in\s+(?:the\s+)?(?:binary\s+(?:representation\s+of\s+)?)?(\d+)", tl)
    if not m:
        return None
    return bin(int(m.group(1))).count("1")


def _try_dice(task):
    tl = task.lower()
    if "odds" not in tl and "probability" not in tl and "chance" not in tl:
        return None
    # Remove parenthetical examples like "(that '1d6' represents ...)" which
    # would otherwise be counted as real dice.
    clean = re.sub(r"\([^)]*(?:represent|example|ex\.)[^)]*\)", " ", tl)
    clean = clean.split("assume")[0]
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", clean)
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
    m = re.search(r"(?:rolling|roll(?:ing)?|of)\s+(?:exactly\s+|at\s+least\s+|a\s+total\s+of\s+)?(\d+)", tl)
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


# ---------------------------------------------------------------- family trees

_GENDER_HINTS = {
    "nova": "f", "zoe": "f", "elizabeth": "f", "mia": "f", "willow": "f",
    "alice": "f", "emma": "f", "olivia": "f", "sophia": "f", "ava": "f",
    "charlotte": "f", "amelia": "f", "grace": "f", "chloe": "f", "lily": "f",
    "oliver": "m", "samuel": "m", "charles": "m", "james": "m", "william": "m",
    "george": "m", "henry": "m", "thomas": "m", "jack": "m", "leo": "m",
    "liam": "m", "noah": "m", "ethan": "m", "david": "m", "peter": "m",
    "john": "m", "mary": "f", "sarah": "f", "anna": "f", "clara": "f",
    "mark": "m", "paul": "m", "luke": "m", "anna": "f", "kate": "f",
    "ben": "m", "tom": "m", "harry": "m", "ruth": "f", "rose": "f",
}


def _genders(task, env):
    """Guess a gender (m/f) for each capitalized name in the task."""
    names = sorted(set(re.findall(r"\b[A-Z][a-z]+\b", task)) - {"What", "They", "Respond", "Assume"})
    out = dict(_GENDER_HINTS)
    if env is not None and names:
        try:
            r = env.small("Classify each of these first names as typically male or typically "
                          "female. Reply one per line as 'Name: male' or 'Name: female'.\n"
                          + ", ".join(names))
            for line in r.splitlines():
                mm = re.search(r"(\w+)\s*:\s*(male|female)", line, re.I)
                if mm:
                    out[mm.group(1).lower()] = "m" if mm.group(2).lower().startswith("m") else "f"
        except Exception:
            pass
    return out


def _try_family(task, env):
    tl = task.lower()
    if "married" not in tl and "related" not in tl:
        return None
    qm = re.search(r"what is (\w+) to (\w+)|how is (\w+) related to (\w+)", task, re.I)
    if not qm:
        return None
    subject = (qm.group(1) or qm.group(3)).lower()
    target = (qm.group(2) or qm.group(4)).lower()
    if subject == target:
        return "self"

    spouses = {}
    parents = {}
    children = {}
    last_couple = None

    def add_spouse(a, b):
        spouses.setdefault(a, set()).add(b)
        spouses.setdefault(b, set()).add(a)

    def add_child(par, ch):
        parents.setdefault(ch, set()).add(par)
        children.setdefault(par, set()).add(ch)

    for sent in re.split(r"[.\n]", task):
        s = sent.strip()
        if not s:
            continue
        m = re.search(r"(\w+) is married to (\w+)", s, re.I)
        if m:
            a, b = m.group(1).lower(), m.group(2).lower()
            add_spouse(a, b)
            last_couple = (a, b)
            continue
        m = re.search(r"(\w+) and (\w+) are married", s, re.I)
        if m:
            a, b = m.group(1).lower(), m.group(2).lower()
            add_spouse(a, b)
            last_couple = (a, b)
            continue
        m = re.search(r"(\w+) and (\w+) have (?:a|an|\d+)?\s*child(?:ren)? (?:called|named) (.+)", s, re.I)
        if m:
            a, b = m.group(1).lower(), m.group(2).lower()
            add_spouse(a, b)
            last_couple = (a, b)
            for ch in re.split(r",| and ", m.group(3)):
                ch = ch.strip().lower()
                if ch:
                    add_child(a, ch)
                    add_child(b, ch)
            continue
        m = re.search(r"they have (?:a child|children) (?:called|named) (.+)", s, re.I)
        if m and last_couple:
            for ch in re.split(r",| and ", m.group(1)):
                ch = ch.strip().lower()
                if ch:
                    add_child(last_couple[0], ch)
                    add_child(last_couple[1], ch)
            continue
        m = re.search(r"(\w+) is the (mother|father|son|daughter) of (\w+)", s, re.I)
        if m:
            a, rel, b = m.group(1).lower(), m.group(2).lower(), m.group(3).lower()
            if rel in ("mother", "father"):
                add_child(a, b)
            else:
                add_child(b, a)
            continue

    if subject not in spouses and subject not in parents and subject not in children:
        return None

    # BFS over short relation paths from subject; find target.
    terms = {
        ("up",): ("father", "mother"),
        ("down",): ("son", "daughter"),
        ("sp",): ("husband", "wife"),
        ("up", "up"): ("grandfather", "grandmother"),
        ("up", "up", "up"): ("great-grandfather", "great-grandmother"),
        ("down", "down"): ("grandson", "granddaughter"),
        ("down", "down", "down"): ("great-grandson", "great-granddaughter"),
        ("sp", "up"): ("father-in-law", "mother-in-law"),
        ("down", "sp"): ("son-in-law", "daughter-in-law"),
        ("up", "down"): ("brother", "sister"),
        ("up", "up", "down"): ("uncle", "aunt"),
        ("up", "down", "down"): ("nephew", "niece"),
        ("up", "down", "sp"): ("brother-in-law", "sister-in-law"),
        ("sp", "up", "down"): ("brother-in-law", "sister-in-law"),
        ("up", "sp"): ("father", "mother"),
        ("sp", "down"): ("son", "daughter"),
    }
    start = (subject, ())
    seen = {subject}
    queue = [start]
    while queue:
        node, path = queue.pop(0)
        if len(path) > 3:
            continue
        kind, nxt = path[-1], None
        edges = []
        if node in spouses:
            for s2 in spouses[node]:
                edges.append(("sp", s2))
        if node in parents:
            for c in parents[node]:
                edges.append(("up", c))
        if node in children:
            for c in children[node]:
                edges.append(("down", c))
        for kind, nxt in edges:
            if nxt == subject:
                continue
            npath = path + (kind,)
            if nxt == target:
                if npath in terms:
                    g = _genders(task, env).get(target, "n")
                    return terms[npath][0 if g == "m" else 1] if g in ("m", "f") else {
                        ("up",): "parent", ("down",): "child", ("sp",): "spouse",
                        ("sp", "up"): "parent-in-law", ("down", "sp"): "child-in-law",
                        ("up", "down"): "sibling", ("up", "up"): "grandparent",
                        ("down", "down"): "grandchild", ("up", "up", "down"): "uncle/aunt",
                        ("up", "down", "down"): "nephew/niece",
                        ("up", "down", "sp"): "sibling-in-law", ("sp", "up", "down"): "sibling-in-law",
                    }[npath]
                continue
            if nxt in seen:
                continue
            seen.add(nxt)
            queue.append((nxt, npath))
    return None


# ------------------------------------------------- alternating string swaps

def _try_swaps(task):
    tl = task.lower()
    if "swap" not in tl or "alternat" not in tl:
        return None
    cands = re.findall(r"[01]{3,}", task)
    if not cands:
        return None
    s = max(cands, key=len)
    n = len(s)
    ones, zeros = s.count("1"), s.count("0")
    if n % 2 == 0:
        if ones != zeros:
            return "-1"
        pats = ["01" * (n // 2), "10" * (n // 2)]
    else:
        if ones == zeros:
            return "-1"
        if ones > zeros:
            pats = ["1" + "01" * (n // 2)]
        else:
            pats = ["0" + "10" * (n // 2)]
    best = None
    for p in pats:
        mis = sum(1 for a, b in zip(s, p) if a != b)
        if mis % 2:
            continue
        v = mis // 2
        best = v if best is None else min(best, v)
    return str(best) if best is not None else "-1"


# ------------------------------------------------------------- digit sums

def _try_digits(task):
    tl = task.lower()
    m = re.search(r"(?:sum|digit sum|sum of (?:the )?digits).*?(\d{2,})", tl) if "digit" in tl else None
    if not m:
        m = re.search(r"sum of (?:the )?digits (?:of|in) (\d+)", tl)
    if m and "digit" in tl:
        return str(sum(int(d) for d in m.group(1)))
    m = re.search(r"product of (?:the )?digits (?:of|in) (\d+)", tl)
    if m:
        p = 1
        for d in m.group(1):
            p *= int(d)
        return str(p)
    return None


# ------------------------------------------------------------------- dates

def _parse_date(s):
    s = s.strip()
    for f in ("%Y-%m-%d", "%d %B %Y", "%B %d, %Y", "%B %d %Y", "%d %b %Y",
              "%b %d, %Y", "%b %d %Y", "%m/%d/%Y", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def _try_dates(task):
    tl = task.lower()
    if not re.search(r"\b(19|20)\d{2}\b", task) and not re.search(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", task):
        return None
    m = re.search(r"how many days.*?between\s+(.+?)\s+and\s+(.+?)(?:\?|$)", tl)
    if m:
        d1, d2 = _parse_date(m.group(1)), _parse_date(m.group(2))
        if d1 and d2:
            return str(abs((d2 - d1).days))
    m = re.search(r"day of the week (?:was|is|did|falls on)\s+(?:on\s+)?(.+?)\??$", tl)
    if m:
        d = _parse_date(m.group(1))
        if d:
            return d.strftime("%A")
    m = re.search(r"what date is (\d+) days (after|from|before)\s+(.+?)\??$", tl)
    if m:
        d = _parse_date(m.group(3))
        if d:
            delta = datetime.timedelta(days=int(m.group(1)))
            r = d + delta if m.group(2) != "before" else d - delta
            return r.strftime("%Y-%m-%d")
    return None


# ---------------------------------------------------------- unit conversion

_UNITS = [
    (("millimeter", "millimetre", "mm"), 0.001, "len"),
    (("centimeter", "centimetre", "cm"), 0.01, "len"),
    (("meter", "metre", "m"), 1.0, "len"),
    (("kilometer", "kilometre", "km"), 1000.0, "len"),
    (("inch", "inches", "in"), 0.0254, "len"),
    (("foot", "feet", "ft"), 0.3048, "len"),
    (("yard", "yards", "yd"), 0.9144, "len"),
    (("mile", "miles", "mi"), 1609.344, "len"),
    (("milligram", "mg"), 0.001, "mass"),
    (("gram", "grams", "g"), 1.0, "mass"),
    (("kilogram", "kilograms", "kg"), 1000.0, "mass"),
    (("ounce", "ounces", "oz"), 28.3495, "mass"),
    (("pound", "pounds", "lb", "lbs"), 453.592, "mass"),
    (("stone", "stones"), 6350.29, "mass"),
    (("milliliter", "millilitre", "ml"), 0.001, "vol"),
    (("liter", "litre", "liters", "litres", "l"), 1.0, "vol"),
    (("gallon", "gallons", "gal"), 3.78541, "vol"),
    (("cup", "cups"), 0.236588, "vol"),
    (("pint", "pints"), 0.473176, "vol"),
    (("quart", "quarts"), 0.946353, "vol"),
    (("second", "seconds", "sec", "s"), 1.0, "time"),
    (("minute", "minutes"), 60.0, "time"),
    (("hour", "hours"), 3600.0, "time"),
    (("day", "days"), 86400.0, "time"),
    (("week", "weeks"), 604800.0, "time"),
    (("year", "years"), 31536000.0, "time"),
]


def _lookup_unit(word):
    w = word.lower().rstrip(".")
    for names, fac, cat in _UNITS:
        if w in names:
            return fac, cat
    return None


def _try_units(task):
    tl = task.lower()
    m = re.search(r"how many\s+([a-z]+)\s+(?:are\s+there\s+)?in\s+(\d+(?:\.\d+)?)\s+([a-z]+)", tl)
    if not m:
        m = re.search(r"convert\s+(\d+(?:\.\d+)?)\s+([a-z]+)\s+to\s+([a-z]+)", tl)
        if m:
            m = (m.re.search(r"convert\s+(\d+(?:\.\d+)?)\s+([a-z]+)\s+to\s+([a-z]+)", tl))
    if not m:
        return None
    u2, val, u1 = m.group(1), float(m.group(2)), m.group(3)
    a, ca = _lookup_unit(u1) or (None, None)
    b, cb = _lookup_unit(u2) or (None, None)
    if a is None or b is None or ca != cb:
        return None
    r = val * a / b
    if abs(r - round(r)) < 1e-9:
        return str(int(round(r)))
    return ("%.6f" % r).rstrip("0").rstrip(".")


# ----------------------------------------------------------- combinatorics

def _try_comb(task):
    tl = task.lower()
    m = re.search(r"how many ways.*?choose (\d+).*?from (\d+)", tl)
    if m:
        k, n = int(m.group(1)), int(m.group(2))
        return str(math.comb(n, k))
    m = re.search(r"(\d+)\s*choose\s*(\d+)", tl)
    if m:
        return str(math.comb(int(m.group(1)), int(m.group(2))))
    m = re.search(r"permutations? of (\d+) (?:items|things|objects|elements)(?:\s+taken\s+(\d+))?", tl)
    if m:
        n = int(m.group(1))
        k = int(m.group(2)) if m.group(2) else n
        return str(math.perm(n, k))
    m = re.search(r"how many ways.*?arrange (\d+)", tl)
    if m:
        return str(math.factorial(int(m.group(1))))
    m = re.search(r"factorial of (\d+)|(\d+)!", tl)
    if m:
        return str(math.factorial(int(m.group(1) or m.group(2))))
    return None


def _try_primes(task):
    tl = task.lower()
    m = re.search(r"how many (?:prime numbers|primes).*?between (\d+) and (\d+)", tl)
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    if b > 10 ** 7:
        return None
    sieve = bytearray([1]) * (b + 1)
    sieve[0:2] = b"\x00\x00"
    i = 2
    while i * i <= b:
        if sieve[i]:
            sieve[i * i::i] = b"\x00" * len(sieve[i * i::i])
        i += 1
    return str(sum(sieve[a:b + 1]))


def _try_percent(task):
    tl = task.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:of|off)\s*\$?(\d+(?:\.\d+)?)", tl)
    if m:
        v = float(m.group(1)) / 100.0 * float(m.group(2))
        if abs(v - round(v)) < 1e-9:
