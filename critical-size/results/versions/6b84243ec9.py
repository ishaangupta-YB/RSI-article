
"""Version 2: more deterministic handlers (animals, Caesar, reversal, letter
counts, units, combinatorics, dates, digit sums), then LLM-written programs,
then a direct LLM answer."""

import re
import math
import datetime
import itertools
import fractions

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def _fmt(n, task):
    tl = task.lower()
    if "hex" in tl:
        return "0x%x" % n
    if "binary" in tl:
        return bin(n)
    return str(n)


def _eval_one(text):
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


LEGS = {"chicken": 2, "hen": 2, "rooster": 2, "duck": 2, "goose": 2, "bird": 2,
        "owl": 2, "eagle": 2, "penguin": 2, "ostrich": 2, "sparrow": 2,
        "woodlouse": 6, "woodlouses": 6, "ant": 6, "ants": 6, "bee": 6,
        "bees": 6, "fly": 6, "flies": 6, "beetle": 6, "beetles": 6,
        "butterfly": 6, "butterflies": 6, "spider": 8, "spiders": 8,
        "scorpion": 8, "scorpions": 8, "crab": 8, "crabs": 8,
        "octopus": 8, "octopuses": 8, "cat": 4, "cats": 4, "dog": 4,
        "dogs": 4, "cow": 4, "cows": 4, "pig": 4, "pigs": 4, "horse": 4,
        "horses": 4, "sheep": 4, "goat": 4, "goats": 4, "mouse": 4,
        "mice": 4, "rat": 4, "rats": 4, "rabbit": 4, "rabbits": 4,
        "fox": 4, "foxes": 4, "bear": 4, "bears": 4, "lion": 4, "lions": 4,
        "tiger": 4, "tigers": 4, "elephant": 4, "elephants": 4,
        "deer": 4, "wolf": 4, "wolves": 4, "zebra": 4, "zebras": 4,
        "giraffe": 4, "giraffes": 4, "donkey": 4, "donkeys": 4,
        "fish": 0, "fishes": 0, "snake": 0, "snakes": 0, "starfish": 0,
        "starfishs": 0, "starfishes": 0, "worm": 0, "worms": 0,
        "snail": 0, "snails": 0, "jellyfish": 0, "human": 2, "humans": 2,
        "person": 2, "people": 2, "child": 2, "children": 2}


def _try_legs(task):
    tl = task.lower()
    if "leg" not in tl:
        return None
    total = 0
    found = False
    for m in re.finditer(r"(\d+)\s+([a-z\-]+?)(?:s\b|\b)", tl):
        n = int(m.group(1))
        name = m.group(2).rstrip("-")
        if name in LEGS:
            total += n * LEGS[name]
            found = True
        else:
            sing = name[:-1] if name.endswith("s") else name
            if sing in LEGS:
                total += n * LEGS[sing]
                found = True
    if not found:
        return None
    return str(total)


def _caesar_shift(text, shift):
    out = []
    for c in text:
        if "a" <= c <= "z":
            out.append(chr((ord(c) - ord("a") - shift) % 26 + ord("a")))
        elif "A" <= c <= "Z":
            out.append(chr((ord(c) - ord("A") - shift) % 26 + ord("A")))
        else:
            out.append(c)
    return "".join(out)


COMMON = set("the and that have for not with you this but his from they say her one all "
             "would there their what out about who get which when make can like time "
             "just him into people year good me know take than then look way some no "
             "come could it its is be was to of in on at as it seems to serves very "
             "well our common".split())


def _try_caesar(task):
    tl = task.lower()
    if "caesar" not in tl:
        return None
    m = re.search(r"cipher(?:\s+text)?:\s*(.+?)(?:\.\s+provide|$)", task, re.S | re.I)
    if not m:
        m = re.search(r"(?:decrypt|decipher)[^:]*:\s*(.+)$", task, re.S | re.I)
    if not m:
        return None
    text = m.group(1).strip().rstrip(".").strip()
    if not re.search(r"[a-zA-Z]", text):
        return None
    best, best_score = None, -1
    for shift in range(26):
        dec = _caesar_shift(text, shift)
        words = re.findall(r"[a-z]+", dec.lower())
        if not words:
            continue
        score = sum(w in COMMON for w in words) * 2 + sum(
            sum(c in "aeiou" for c in w) / max(1, len(w)) > 0.25 for w in words)
        if score > best_score:
            best, best_score = dec, shift
    return best if best is not None else None


def _try_reverse(task):
    tl = task.lower()
    if "backward" not in tl and "backwards" not in tl:
        return None
    m = re.search(r"backward[s]?\s*(?:\(example[^)]*\))?\s*[:\s]*[\"']?([a-zA-Z]+)[\"']?", task, re.I)
    if not m:
        return None
    return m.group(1)[::-1]


def _try_letter_count(task):
    tl = task.lower()
    if not re.search(r"how many times", tl):
        return None
    m = re.search(r"(?:letter|character|digit)\s+[\"']([a-z0-9])[\"']", tl)
    if not m:
        m = re.search(r"[\"']([a-z0-9])[\"']\s+(?:appear|occurs?|appears)", tl)
    if not m:
        return None
    ch = m.group(1)
    tm = re.search(r"text\s*:\s*[\"']?(.+?)[\"']?\s*$", task, re.I)
    if not tm:
        tm = re.search(r"in\s+(?:the\s+)?text\s*:?\s*[\"'](.+)[\"']", task, re.I)
    if not tm:
        return None
    body = tm.group(1)
    if not re.search(r"[a-z0-9]", ch):
        return None
    if "case" in tl and "case" not in body.lower():
        pass
    return str(body.count(ch))


UNITS = {"meter": 1.0, "meters": 1.0, "m": 1.0, "kilometer": 1000.0,
         "kilometers": 1000.0, "km": 1000.0, "centimeter": 0.01,
         "centimeters": 0.01, "cm": 0.01, "millimeter": 0.001,
         "millimeters": 0.001, "mm": 0.001, "inch": 0.0254, "inches": 0.0254,
         "foot": 0.3048, "feet": 0.3048, "ft": 0.3048, "yard": 0.9144,
         "yards": 0.9144, "mile": 1609.344, "miles": 1609.344,
         "gram": 0.001, "grams": 0.001, "g": 0.001, "kilogram": 1.0,
         "kilograms": 1.0, "kg": 1.0, "milligram": 1e-6, "milligrams": 1e-6,
         "pound": 0.45359237, "pounds": 0.45359237, "ounce": 0.028349523,
         "ounces": 0.028349523, "liter": 1.0, "liters": 1.0, "l": 1.0,
         "milliliter": 0.001, "milliliters": 0.001, "ml": 0.001,
         "gallon": 3.785411784, "gallons": 3.785411784,
         "second": 1.0, "seconds": 1.0, "minute": 60.0, "minutes": 60.0,
         "hour": 3600.0, "hours": 3600.0, "day": 86400.0, "days": 86400.0,
         "week": 604800.0, "weeks": 604800.0}


def _try_units(task):
    tl = task.lower()
    if not re.search(r"convert|how many|equals?", tl):
        return None
    m = re.search(r"([\d.]+)\s*([a-z]+)\s*(?:to|in|into)\s*([a-z]+)", tl)
    if not m:
        return None
    val, src, dst = float(m.group(1)), m.group(2), m.group(3)
    if src in UNITS and dst in UNITS:
        r = val * UNITS[src] / UNITS[dst]
        if r == int(r):
            return str(int(r))
        return ("%.6f" % r).rstrip("0").rstrip(".")
    return None


def _try_comb(task):
    tl = task.lower()
    m = re.search(r"how many (?:different\s+)?ways", tl)
    if not m:
        return None
    nums = re.findall(r"(\d+)", task)
    if not nums:
        return None
    vals = [int(x) for x in nums]
    if re.search(r"permutation", tl):
        n, k = vals[0], vals[1]
        return str(math.perm(n, k))
    if re.search(r"combinat|choose|select|committee|hand", tl):
        if len(vals) >= 2:
            n, k = vals[0], vals[1]
            return str(math.comb(n, k))
    return None


def _try_date(task):
    tl = task.lower()
    if not re.search(r"date|day of the week|weekday|days? (?:after|before|between)", tl):
        return None
    dates = re.findall(r"([a-z]+ \d{1,2},? \d{4}|\d{4}-\d{2}-\d{2})", task)
    if not dates:
        return None
    parsed = []
    for d in dates:
        try:
            parsed.append(datetime.date.fromisoformat(d))
        except Exception:
            try:
                parsed.append(datetime.datetime.strptime(d.replace(",", ""), "%B %d %Y").date())
            except Exception:
                pass
    if not parsed:
        return None
    if "day of the week" in tl or "weekday" in tl:
        return parsed[0].strftime("%A")
    m = re.search(r"(\d+)\s*days?\s+(?:after|later)", tl)
    if m and len(parsed) >= 1:
        return str(parsed[0] + datetime.timedelta(days=int(m.group(1))))
    if len(parsed) >= 2:
        return str(abs((parsed[0] - parsed[1]).days))
    return None


def _try_digitsum(task):
    tl = task.lower()
    if not re.search(r"sum of (?:the )?(?:digits|all digits)", tl):
        return None
    m = re.search(r"(\d+)", task)
    if not m:
        return None
    return str(sum(int(d) for d in m.group(1)))


def _code_answer(task, env):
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
    for handler in (_try_eval, _try_legs, _try_caesar, _try_reverse,
                    _try_letter_count, _try_base, _try_bits, _try_dice,
                    _try_units, _try_comb, _try_date, _try_digitsum):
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
