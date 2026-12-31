
"""Version 2: deterministic handlers for many task families, then LLM-written
Python programs, then a direct LLM answer as last resort."""

import re
import math
import datetime
from fractions import Fraction
from decimal import Decimal, localcontext

FENCE = "`" * 3

WORDS = set("""the and of to in is that it was for on with as his her they be at by
from or an this but not are have had what when which who you your all can will
more if out so said about into them than other many then these some time very
after him came body before under over between because man woman people world
life work part year back give day good new great use way may each she he we""".split())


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


def _try_caesar(task):
    """Caesar cipher: try all 26 shifts, pick the most English-looking one."""
    m = re.search(r"caesar(?:\s+cipher)?(?:\s+text)?[:,\s]+([A-Z][A-Z\s]+?)[.\s]*$", task.strip())
    if not m:
        m = re.search(r"decrypt[^:]*:\s*([A-Z][A-Z\s]+)", task)
    if not m:
        return None
    text = m.group(1).strip()
    if not re.fullmatch(r"[A-Z]+(?:\s+[A-Z]+)*", text):
        return None
    best, best_score = None, -1
    for s in range(26):
        dec = "".join(chr((ord(c) - 65 - s) % 26 + 65) if c.isalpha() else c for c in text)
        words = dec.lower().split()
        score = sum(1 for w in words if w in WORDS) * 2 + sum(1 for w in words if w and w[-1] == "e")
        if score > best_score:
            best_score, best = score, dec
    if best is None or best_score <= 0:
        return None
    return best


def _dec_str(fr):
    """Format a Fraction as an exact decimal if possible, else as a/b."""
    d = fr.denominator
    a, b = d, 1
    while a % 2 == 0:
        a //= 2
    while a % 5 == 0:
        a //= 5
    if a == 1:
        with localcontext() as ctx:
            ctx.prec = 60
            v = Decimal(fr.numerator) / Decimal(fr.denominator)
            s = format(v, "f")
            if "." in s:
                s = s.rstrip("0").rstrip(".")
            return s or "0"
    return "%d/%d" % (fr.numerator, fr.denominator)


def _try_coins(task):
    """Binomial coin-flip probabilities."""
    tl = task.lower()
    if "flip" not in tl and "coin" not in tl and "toss" not in tl:
        return None
    m = re.search(r"(?:exactly|at least|at most|or more|or fewer)?\s*(\d+)\s*(?:heads?|tails?)\D+?(\d+)\s*(?:fair\s+)?(?:coin\s+)?(?:flips?|tosses?)", tl)
    if not m:
        return None
    k, n = int(m.group(1)), int(m.group(2))
    if "tails" in tl:
        k = n - k
    total = Fraction(0)
    if re.search(r"at\s+least|or\s+more", tl):
        rng = range(k, n + 1)
    elif re.search(r"at\s+most|or\s+fewer|or\s+less", tl):
        rng = range(0, k + 1)
    else:
        rng = [k]
    for i in rng:
        total += Fraction(math.comb(n, i), 2 ** n)
    return _dec_str(total)


def _try_yearrate(task):
    """Rate chains like 'works W weeks every month, D days every week, paid P every day, for a year'."""
    tl = task.lower()
    if not re.search(r"\byear\b", tl) or not re.search(r"(?:every|per|a)\s*(?:day|week|month)", tl):
        return None
    w = re.search(r"(\d+)\s*weeks?\s*(?:every|per|a)\s*month", tl)
    d = re.search(r"(\d+)\s*days?\s*(?:every|per|a)\s*week", tl)
    p = re.search(r"(?:paid|earns|gets?|salary of|makes?)\s*[£$€]?\s*(\d+)(?:\.\d+)?\s*(?:every|per|a)\s*day", tl)
    if w and d and p:
        return _fmt(int(w.group(1)) * 12 * int(d.group(1)) * int(p.group(1)), task)
    return None


UNITS = {
    "mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "meter": 1.0, "meters": 1.0,
    "mile": 1609.344, "miles": 1609.344, "foot": 0.3048, "feet": 0.3048,
    "inch": 0.0254, "inches": 0.0254, "yard": 0.9144, "yards": 0.9144,
    "mg": 0.001, "g": 1.0, "gram": 1.0, "grams": 1.0, "kg": 1000.0,
    "pound": 453.59237, "pounds": 453.59237, "lb": 453.59237, "lbs": 453.59237,
    "ounce": 28.349523125, "ounces": 28.349523125, "oz": 28.349523125,
    "ml": 1.0, "l": 1000.0, "liter": 1000.0, "liters": 1000.0,
    "gallon": 3785.411784, "gallons": 3785.411784,
    "second": 1.0, "seconds": 1.0, "minute": 60.0, "minutes": 60.0,
    "hour": 3600.0, "hours": 3600.0, "day": 86400.0, "days": 86400.0,
    "week": 604800.0, "weeks": 604800.0,
}


def _lookup(u):
    u = u.strip().lower()
    if u in UNITS:
        return u
    if u.endswith("s") and u[:-1] in UNITS:
        return u[:-1]
    if u + "s" in UNITS:
        return u + "s"
    return None


def _try_unit(task):
    tl = task.lower()
    m = re.search(r"how many\s+([a-z]+)\s+(?:are|is)?\s*(?:there )?(?:in|of)\s+([\d.,]+)\s*([a-z]+)", tl)
    if not m:
        m = re.search(r"convert\s+([\d.,]+)\s*([a-z]+)\s+to\s+([a-z]+)", tl)
        if m:
            val, src, dst = m.group(1), m.group(2), m.group(3)
            s, d = _lookup(src), _lookup(dst)
            if s and d:
                v = float(val.replace(",", "")) * UNITS[s] / UNITS[d]
                return str(int(v)) if v == int(v) else repr(v)
            return None
        return None
    dst, val, src = m.group(1), m.group(2), m.group(3)
    s, d = _lookup(src), _lookup(dst)
    if not s or not d:
        return None
    v = float(val.replace(",", "")) * UNITS[s] / UNITS[d]
    return str(int(v)) if v == int(v) else repr(v)


def _try_comb(task):
    """Combinatorics counting."""
    tl = task.lower()
    m = re.search(r"(\d+)\s*choose\s*(\d+)", tl)
    if m:
        return str(math.comb(int(m.group(1)), int(m.group(2))))
    m = re.search(r"how many ways.*?(?:choose|select|pick)\s+(\d+)\D+(\d+)", tl)
    if m and "order" not in tl:
        return str(math.comb(int(m.group(2)), int(m.group(1))))
    m = re.search(r"how many (?:distinct )?(?:ways|arrangements|orderings|permutations).*?(?:arrange|order|permute|line up|sequence)\s+(\d+)", tl)
    if m:
        return str(math.factorial(int(m.group(1))))
    m = re.search(r"permutations?\s+of\s+(\d+)\s+(?:things|objects|items|elements)?\s*(?:taken|chosen)?\s*(\d+)?", tl)
    if m:
        n = int(m.group(1))
        k = int(m.group(2)) if m.group(2) else n
        return str(math.perm(n, k))
    m = re.search(r"how many.*?(\d+)[^0-9]+(\d+)", tl)
    if m and ("committee" in tl or "hand" in tl or "combination" in tl or "subset" in tl):
        return str(math.comb(int(m.group(1)), int(m.group(2))))
    return None


DATE_FORMATS = ["%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y",
                "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%B %d", "%b %d", "%m/%d", "%d %B"]


def _parse_date(s):
    s = s.strip().rstrip(".,")
    for f in DATE_FORMATS:
        try:
            d = datetime.datetime.strptime(s, f)
            if d.year == 1900:
                d = d.replace(year=datetime.date.today().year)
            return d.date()
        except ValueError:
            continue
    return None


def _try_dates(task):
    tl = task.lower()
    m = re.search(r"how many days (?:are there )?between\s+(.+?)\s+and\s+(.+?)(?:\?|$|,|\.)", tl)
    if m:
        a, b = _parse_date(m.group(1)), _parse_date(m.group(2))
        if a and b:
            return str(abs((b - a).days))
    m = re.search(r"(?:what|which) (?:day of the week|weekday) (?:was|is|will be)\s+(.+?)(?:\?|$|\.)", tl)
    if m:
        d = _parse_date(m.group(1))
        if d:
            return d.strftime("%A")
    m = re.search(r"(\d+)\s*days? (?:after|before|from)\s+(.+?)(?:\?|$|\.)", tl)
    if m:
        d = _parse_date(m.group(2))
        if d:
            r = d + datetime.timedelta(days=int(m.group(1)) * (-1 if "before" in tl else 1))
            return r.strftime("%Y-%m-%d")
    return None


def _try_digitsum(task):
    tl = task.lower()
    m = re.search(r"(?:digit sum|sum of (?:the )?digits)\s*(?:of)?\s*(\d+)", tl)
    if m:
        return str(sum(int(c) for c in m.group(1)))
    return None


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


def _try_primes(task):
    tl = task.lower()
    m = re.search(r"is\s+(\d+)\s+(?:a\s+)?prime", tl)
    if m:
        return "yes" if _is_prime(int(m.group(1))) else "no"
    m = re.search(r"largest (?:prime )?factor of\s+(\d+)", tl)
    if m:
        n = int(m.group(1))
        for i in range(int(n ** 0.5) + 1, 1, -1):
            if n % i == 0 and _is_prime(i):
                return str(i)
        return str(n)
    m = re.search(r"(\d+)(?:th|st|nd|rd)\s+prime", tl)
    if m:
        k, n, c = int(m.group(1)), 1, 0
        while c < k:
            n += 1
            if _is_prime(n):
                c += 1
        return str(n)
    m = re.search(r"how many primes.*?(?:below|less than|under)\s+(\d+)", tl)
    if m:
        return str(sum(1 for i in range(2, int(m.group(1))) if _is_prime(i)))
    m = re.search(r"sum of (?:all )?primes.*?(?:below|less than|under)\s+(\d+)", tl)
    if m:
        return str(sum(i for i in range(2, int(m.group(1))) if _is_prime(i)))
    return None


def _try_gcdlcm(task):
    tl = task.lower()
    m = re.search(r"(?:greatest common divisor|gcd|highest common factor|hcf) of\s+(\d+)\s*(?:,|and)\s*(\d+)", tl)
    if m:
        return str(math.gcd(int(m.group(1)), int(m.group(2))))
    m = re.search(r"(?:least common multiple|lcm|lowest common multiple) of\s+(\d+)\s*(?:,|and)\s*(\d+)", tl)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return str(a * b // math.gcd(a, b))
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
                    _try_coins, _try_yearrate, _try_unit, _try_comb, _try_dates,
                    _try_digitsum, _try_primes, _try_gcdlcm):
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
