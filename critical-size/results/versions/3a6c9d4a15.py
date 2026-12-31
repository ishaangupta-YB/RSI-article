
"""Version 2: deterministic handlers for many task families, then LLM-written
Python programs, then a direct LLM answer as last resort."""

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
    """Reverse a word or a comma-separated list of words."""
    tl = task.lower()
    if "backward" in tl or "backwards" in tl or "reversed" in tl or "reverse" in tl:
        m = re.search(r'["\']?([a-zA-Z]+)["\']?\s*(?:\(|$)', task)
        if "reverse this list of words" in tl or ("list of words" in tl and "reverse" in tl):
            m2 = re.search(r"words:\s*(.+)$", task, re.S)
            if m2:
                items = [w.strip() for w in m2.group(1).split(",") if w.strip()]
                return ", ".join(reversed(items))
        m3 = re.search(r'(?:"|\b)([a-zA-Z]+)(?:"|\b)\s*(?:\(|$)', task)
        if m3:
            w = m3.group(1)
            if w.lower() not in ("reverse", "backward", "backwards", "word", "spell", "example"):
                return w[::-1]
    return None


def _try_letter_count(task):
    """Count occurrences of a letter in a quoted text."""
    m = re.search(r'letter\s+"([^"])"', task, re.I)
    if not m:
        m = re.search(r"letter\s+'([^'])'", task, re.I)
    if not m:
        return None
    ch = m.group(1).lower()
    m2 = re.search(r'text:\s*"([^"]*)"', task, re.S)
    if not m2:
        m2 = re.search(r"[:\"]\s*\"?([^\"]+)\"?\s*$", task)
    if not m2:
        return None
    text = m2.group(1)
    if "case" in task.lower() and "case sensitive" not in task.lower():
        return str(text.lower().count(ch))
    return str(text.count(ch) + text.count(ch.upper()))


def _try_digit_sum(task):
    tl = task.lower()
    if "digit sum" in tl or ("sum of" in tl and "digits" in tl):
        m = re.search(r"(\d+)", tl)
        if m:
            return str(sum(int(d) for d in m.group(1)))
    return None


def _try_counting(task):
    """Permutation / combination counting."""
    tl = task.lower()
    m = re.search(r"(\d+)\s*choose\s*(\d+)", tl) or re.search(r"c\((\d+)\s*,\s*(\d+)\)", tl)
    if m:
        n, k = int(m.group(1)), int(m.group(2))
        if 0 <= k <= n:
            return str(math.comb(n, k))
    m = re.search(r"(\d+)\s*p\s*(\d+)", tl)
    if m:
        n, k = int(m.group(1)), int(m.group(2))
        if 0 <= k <= n:
            return str(math.perm(n, k))
    if re.search(r"how many (?:distinct )?(?:ways|permutations)", tl):
        m = re.search(r"permutations? of (\d+)", tl)
        if m and "distinct" not in tl:
            return str(math.factorial(int(m.group(1))))
    return None


def _try_dates(task):
    tl = task.lower()
    if "day of the week" in tl or "what day" in tl:
        m = re.search(r"([a-z]+ \d{1,2},? \d{4})", task)
        if m:
            try:
                d = datetime.datetime.strptime(m.group(1).replace(",", ""), "%B %d %Y")
                return d.strftime("%A")
            except ValueError:
                pass
    m = re.search(r"how many days (?:are there )?between (.+?) and (.+?)[?.]?$", tl)
    if m:
        fmts = ["%B %d, %Y", "%Y-%m-%d", "%d %B %Y", "%m/%d/%Y"]
        d1 = d2 = None
        for f in fmts:
            try:
                d1 = datetime.datetime.strptime(m.group(1).strip(), f)
                d2 = datetime.datetime.strptime(m.group(2).strip().rstrip("?. "), f)
                break
            except ValueError:
                continue
        if d1 and d2:
            return str(abs((d2 - d1).days))
    return None


def _try_units(task):
    """Simple unit conversions."""
    tl = task.lower()
    m = re.search(r"how many (\w+) (?:are )?(?:there )?in ([\d.]+) (\w+)", tl)
    if not m:
        return None
    to, val, frm = m.group(1), float(m.group(2)), m.group(3)
    table = {
        ("meter", "meter"): 1.0, ("metre", "metre"): 1.0,
        ("kilometer", "meter"): 1000.0, ("meter", "kilometer"): 0.001,
        ("centimeter", "meter"): 0.01, ("meter", "centimeter"): 100.0,
        ("millimeter", "meter"): 0.001, ("meter", "millimeter"): 1000.0,
        ("inch", "centimeter"): 2.54, ("centimeter", "inch"): 1 / 2.54,
        ("foot", "meter"): 0.3048, ("meter", "foot"): 1 / 0.3048,
        ("mile", "kilometer"): 1.609344, ("kilometer", "mile"): 1 / 1.609344,
        ("gram", "gram"): 1.0, ("kilogram", "gram"): 1000.0, ("gram", "kilogram"): 0.001,
        ("pound", "kilogram"): 0.45359237, ("kilogram", "pound"): 1 / 0.45359237,
        ("ounce", "gram"): 28.349523125, ("gram", "ounce"): 1 / 28.349523125,
        ("liter", "liter"): 1.0, ("litre", "litre"): 1.0,
        ("gallon", "liter"): 3.785411784, ("liter", "gallon"): 1 / 3.785411784,
        ("hour", "minute"): 60.0, ("minute", "hour"): 1 / 60.0,
        ("hour", "second"): 3600.0, ("second", "hour"): 1 / 3600.0,
        ("day", "hour"): 24.0, ("hour", "day"): 1 / 24.0,
        ("week", "day"): 7.0, ("day", "week"): 1 / 7.0,
        ("year", "day"): 365.0, ("day", "year"): 1 / 365.0,
    }
    for (a, b), f in table.items():
        if frm.startswith(a) and to.startswith(b):
            r = val * f
            if r == int(r):
                return str(int(r))
            return "%.4f" % r
    return None


def _try_family(task):
    """Simple family-relationship questions from marriage/child statements."""
    tl = task.lower()
    if "married" not in tl and "child" not in tl:
        return None
    m = re.search(r"how is (\w+) related to (\w+)", tl)
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    people = set(re.findall(r"\b([A-Z][a-z]+)\b", task))
    people.discard("They")
    # Build relation graph
    rel = {}  # person -> list of (other, relation)
    for mm in re.finditer(r"(\w+) is married to (\w+)", task, re.I):
        x, y = mm.group(1), mm.group(2)
        rel.setdefault(x, []).append((y, "spouse"))
        rel.setdefault(y, []).append((x, "spouse"))
    for mm in re.finditer(r"child called (\w+)", task, re.I):
        pass
    for mm in re.finditer(r"have a child called (\w+)", task, re.I):
        child = mm.group(1)
        # find the couple mentioned before this
        seg = task[:mm.start()].lower()
        couple = re.findall(r"(\w+) is married to (\w+)", seg)
        if couple:
            x, y = couple[-1]
            rel.setdefault(child, []).append((x, "parent"))
            rel.setdefault(child, []).append((y, "parent"))
            rel.setdefault(x, []).append((child, "child"))
            rel.setdefault(y, []).append((child, "child"))
    # BFS from a to b
    if a not in rel:
        return None
    from collections import deque
    q = deque([(a, ())])
    seen = {a}
    while q:
        cur, path = q.popleft()
        if cur == b:
            seq = [p[1] for p in path]
            if seq == ["spouse"]:
                return "wife" if any(x[0] == b and False for x in rel.get(b, [])) else "spouse"
            if seq == ["parent"]:
                return "parent"
            if seq == ["child"]:
                return "child"
            if seq == ["spouse", "child"]:
                return "child"
            if seq == ["child", "spouse"]:
                return "child-in-law"
            if seq == ["spouse", "parent"]:
                return "parent"
            return "-".join(seq)
        for nxt, r in rel.get(cur, []):
            if nxt not in seen:
                seen.add(nxt)
                q.append((nxt, path + ((cur, r),)))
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
                    _try_letter_count, _try_digit_sum, _try_counting, _try_dates,
                    _try_units, _try_family):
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
