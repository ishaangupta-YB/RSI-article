
"""Version 2: more deterministic handlers (Caesar, animal legs, age average,
digit sums, dates, combinatorics), better codegen prompt, direct fallback."""

import re
import math
import itertools
import datetime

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


# ---------------- new handlers ----------------

_CAESAR_WORDS = set("""THE AND THAT HAVE WITH THIS YOU NOT ARE FOR BUT HIS FROM WAS WERE THEY
WHEN WHAT YOUR CAN SAID THERE EACH WHICH SHE THEIR SAID IF WILL MUST BE GOING ME EXCUSE
LEAVE I OUT ABOUT WOULD COULD OTHER INTO HAS MORE HER TWO LIKE HIM SEE TIME NO WAY MAKE
THAN FIRST BEEN CALL WHO ITS NOW FIND LONG DOWN DAY DID GET COME MADE MAY PART OVER NEW
EVEN MOST AFTER ALSO MANY BEFORE MOVE MUST BECAUSE DOES THROUGH YEARS"".split()")


def _try_caesar(task):
    tl = task.lower()
    if "caesar" not in tl and "cipher" not in tl and "shift" not in tl:
        return None
    m = re.search(r"(?:text|cipher(?:\s*text)?|message)\s*(?:text)?\s*[:\-]?\s*([A-Za-z][A-Za-z0-9\s\.,;:!'\-]+)", task, re.I)
    if not m:
        return None
    # take the longest uppercase run of letters/spaces
    runs = re.findall(r"[A-Z][A-Z\s\.,;:!'\-]{10,}", task)
    if not runs:
        return None
    text = max(runs, key=len).strip()
    if not re.search(r"[A-Z]{3,}", text):
        return None
    best, best_score = None, -1
    for shift in range(26):
        dec = ""
        for ch in text:
            if "A" <= ch <= "Z":
                dec += chr((ord(ch) - 65 - shift) % 26 + 65)
            else:
                dec += ch
        words = re.findall(r"[A-Z]+", dec)
        score = sum(1 for w in words if w in _CAESAR_WORDS) * 10 + \
            sum(1 for w in words if len(w) >= 2 and w in _CAESAR_WORDS)
        # vowel ratio sanity
        letters = [c for c in dec if c.isalpha()]
        if letters:
            v = sum(1 for c in letters if c in "AEIOU")
            score += (v / len(letters)) * 5
        if score > best_score:
            best_score, best = score, dec
    if best is None:
        return None
    return re.sub(r"\s+", " ", best).strip()


_LEGS = {
    "cricket": 6, "crickets": 6, "grasshopper": 6, "grasshoppers": 6,
    "mantis": 6, "mantiss": 6, "mantises": 6, "praying": 6,
    "ant": 6, "ants": 6, "bee": 6, "bees": 6, "beetle": 6, "beetles": 6,
    "fly": 6, "flies": 6, "butterfly": 6, "butterflies": 6,
    "spider": 8, "spiders": 8,
    "crab": 10, "crabs": 10, "lobster": 10, "lobsters": 10,
    "scorpion": 8, "scorpions": 8,
    "jellyfish": 0, "jellyfishs": 0, "jellyfishes": 0,
    "leech": 0, "leechs": 0, "leeches": 0, "worm": 0, "worms": 0,
    "snake": 0, "snakes": 0, "fish": 0, "fishes": 0,
    "deer": 4, "deers": 4, "dog": 4, "dogs": 4, "cat": 4, "cats": 4,
    "horse": 4, "horses": 4, "cow": 4, "cows": 4, "cattle": 4,
    "sheep": 4, "goat": 4, "goats": 4, "pig": 4, "pigs": 4,
    "mouse": 4, "mice": 4, "rat": 4, "rats": 4, "rabbit": 4, "rabbits": 4,
    "elephant": 4, "elephants": 4, "lion": 4, "lions": 4, "tiger": 4, "tigers": 4,
    "bear": 4, "bears": 4, "fox": 4, "foxes": 4, "wolf": 4, "wolves": 4,
    "chicken": 2, "chickens": 2, "hen": 2, "hens": 2, "rooster": 2, "roosters": 2,
    "bird": 2, "birds": 2, "duck": 2, "ducks": 2, "goose": 2, "geese": 2,
    "human": 2, "humans": 2, "person": 2, "people": 2, "man": 2, "men": 2,
    "woman": 2, "women": 2, "child": 2, "children": 2, "penguin": 2, "penguins": 2,
    "ostrich": 2, "ostriches": 2, "owl": 2, "owls": 2,
}


def _try_legs(task):
    tl = task.lower()
    if "legs" not in tl:
        return None
    pairs = re.findall(r"(\d+)\s+([a-z]+(?:\s+[a-z]+?)?s?)", tl)
    total = 0
    found = False
    for num, animal in pairs:
        n = int(num)
        if n == 0:
            continue
        a = animal.strip()
        if a in ("and", "or", "the", "of", "in", "if", "have", "has", "with", "there", "are", "how", "many", "total", "legs", "leg", "you"):
            continue
        # try full phrase then last word
        for key in (a, a.rstrip("s"), a + "s"):
            if key in _LEGS:
                total += n * _LEGS[key]
                found = True
                break
    if not found:
        return None
    return str(total)


def _try_age(task):
    tl = task.lower()
    if "average" not in tl or "age" not in tl:
        return None
    m = re.search(r"(\d+)\s*years?\s*apart", tl)
    m2 = re.search(r"(\d+)\s*years?\s*old", tl)
    if not m or not m2:
        return None
    apart = int(m.group(1))
    young = int(m2.group(2)) if False else int(m2.group(1))
    older = young + apart
    avg = (young + older) / 2
    if avg == int(avg):
        return str(int(avg))
    return str(avg)


def _try_digit_sum(task):
    tl = task.lower()
    m = re.search(r"(?:sum|digit\s*sum)\s+of\s+(?:the\s+)?digits\s+(?:of\s+)?(\d+)", tl)
    if not m:
        m2 = re.search(r"\b(\d{5,})\b", tl)
        if m:
            return str(sum(int(d) for d in m.group(1)))
        if m2 and "digit" in tl and "sum" in tl:
            return str(sum(int(d) for d in m2.group(1)))
    return None


def _try_dates(task):
    tl = task.lower()
    if not ("day" in tl or "date" in tl or "weekday" in tl):
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", tl)
    if not m:
        return None
    d = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if "weekday" in tl or "day of the week" in tl:
        return d.strftime("%A")
    m2 = re.search(r"(\d+)\s*days?\s*(?:after|before|later|earlier)", tl)
    if m2:
        n = int(m2.group(1))
        if "before" in tl or "earlier" in tl:
            n = -n
        return (d + datetime.timedelta(days=n)).isoformat()
    return None


def _try_combi(task):
    tl = task.lower()
    m = re.search(r"how many\s+(?:ways|distinct)", tl)
    if not m:
        return None
    m2 = re.search(r"choose\s+(\d+)|(\d+)\s+choose\s+(\d+)", tl)
    mn = re.findall(r"\b(\d+)\b", tl)
    nums = [int(x) for x in mn]
    if "permutation" in tl or "arrange" in tl or "order" in tl:
        if len(nums) >= 1:
            n = nums[0]
            if len(nums) >= 2 and nums[1] <= n:
                return str(math.perm(n, nums[1]))
            return str(math.factorial(n))
    if "combination" in tl or "choose" in tl:
        if len(nums) >= 2:
            return str(math.comb(nums[0], nums[1]))
    return None


def _code_answer(task, env):
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints exactly the final answer and nothing else. "
        "No input(), no explanation, no example usage. Read the task carefully and "
        "encode every fact it mentions (numbers, names, conditions) in the program; do "
        "the arithmetic in code, not in your head. If the answer is a number, print "
        "just the number without units.\n\nTask: " + task[:1500]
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
    for handler in (_try_eval, _try_base, _try_bits, _try_dice, _try_caesar,
                    _try_legs, _try_age, _try_digit_sum, _try_dates, _try_combi):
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
