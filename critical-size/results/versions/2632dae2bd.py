
"""Self-improving agent: solve() uses deterministic solvers when possible,
then asks the small model to write a Python program that computes the answer,
falling back to answering directly. improve() rewrites the file."""
import re
import math
from math import comb, gcd
from fractions import Fraction

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _code(reply):
    m = re.search(r"```(?:python)?\s*(.*?)```", reply, re.S)
    return m.group(1).strip() if m else None


# ---------- deterministic helpers ----------

_HEX_EXPR = re.compile(r"\( *\((?:[^()]|\([^()]*\))*\) *\)|0x[0-9a-fA-F]+(?:\s*(?:<<|>>|[+\-*/%&|^])\s*0x[0-9a-fA-F]+|\s*[+\-*/%&|^]\s*\(*0x[0-9a-fA-F]+\)*|<<\s*\(*0x[0-9a-fA-F]+\)*)*")


def _try_arith(s):
    """Evaluate one candidate string as arithmetic. Returns string or None."""
    s = s.strip()
    m = re.match(r"^(?:what\s+is|what's|whats|calculate|compute|evaluate|please\s+compute|solve)\s+(.+?)[?.!]?$", s, re.I)
    if m:
        s = m.group(1).strip()
    if not re.search(r"(>>|<<|\+|\-|\*|/|%|&|\||\^|~)", s):
        return None
    if not re.fullmatch(r"[0-9a-fA-FxX\s()+\-*/%<>&|^~]*", s):
        return None
    if not re.search(r"\d", s):
        return None
    try:
        v = eval(s, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if isinstance(v, int):
        if "0x" in s.lower():
            return hex(v) if v >= 0 else "-0x%x" % -v
        return str(v)
    return str(v)


def _arith(task):
    """Evaluate a pure arithmetic / bitwise expression found anywhere in the task."""
    cands = []
    # balanced-paren chunks like ((0xccab << 0x2) + (0xec8 >> 0x2))
    for m in re.finditer(r"\(\s*\((?:[^()]|\([^()]*\))*\)\s*\)(?:\s*[+\-*/%&|^]\s*\((?:[^()]|\([^()]*\))*\))*", task):
        cands.append(m.group(0))
    # whole task and each line
    cands.append(task.strip())
    cands.extend(reversed([l.strip() for l in task.splitlines()]))
    for s in cands:
        r = _try_arith(s)
        if r is not None:
            return r
    return None


def _popcount(task):
    m = re.search(r"how many (?:1 |one |set )?bits.*?(?:number|of)\s+(0x[0-9a-fA-F]+|\d+)", task, re.S | re.I)
    if not m:
        return None
    n = int(m.group(1), 0)
    return str(bin(n).count("1"))


def _altswap(task):
    """Minimum swaps to make a binary string alternating."""
    tl = task.lower()
    if "alternating" not in tl or "swap" not in tl:
        return None
    cands = re.findall(r"(?<![0-9])[01]{4,}(?![0-9])", task)
    if not cands:
        return None
    s = max(cands, key=len)
    c0, c1 = s.count("0"), s.count("1")
    if abs(c0 - c1) > 1:
        return "-1"
    best = None
    for start in "01":
        other = "1" if start == "0" else "0"
        mism = sum(1 for i, ch in enumerate(s) if ch != (start if i % 2 == 0 else other))
        if mism % 2:
            continue
        if best is None or mism // 2 < best:
            best = mism // 2
    return "-1" if best is None else str(best)


LEGS = {
    "human": 2, "man": 2, "woman": 2, "person": 2, "bird": 2, "chicken": 2,
    "duck": 2, "goose": 2, "swan": 2, "owl": 2, "crow": 2, "eagle": 2,
    "hawk": 2, "penguin": 2, "ostrich": 2, "bat": 2, "monkey": 2, "ape": 2,
    "gorilla": 2, "chimpanzee": 2, "kangaroo": 2, "frog": 2, "toad": 2,
    "turkey": 2, "rooster": 2, "hen": 2, "parrot": 2, "flamingo": 2,
    "dog": 4, "cat": 4, "horse": 4, "cow": 4, "pig": 4, "sheep": 4,
    "goat": 4, "mouse": 4, "rat": 4, "rabbit": 4, "deer": 4, "elephant": 4,
    "lion": 4, "tiger": 4, "bear": 4, "fox": 4, "wolf": 4, "lizard": 4,
    "crocodile": 4, "alligator": 4, "turtle": 4, "tortoise": 4, "donkey": 4,
    "zebra": 4, "giraffe": 4, "camel": 4, "hamster": 4, "ferret": 4,
    "otter": 4, "badger": 4, "hippo": 4, "hippopotamus": 4, "rhino": 4,
    "rhinoceros": 4, "buffalo": 4, "bison": 4, "moose": 4, "elk": 4,
    "squirrel": 4, "chipmunk": 4, "beaver": 4, "raccoon": 4, "skunk": 4,
    "porcupine": 4, "hedgehog": 4, "sloth": 4, "armadillo": 4, "koala": 4,
    "panda": 4, "leopard": 4, "cheetah": 4, "jaguar": 4, "panther": 4,
    "lynx": 4, "bobcat": 4, "coyote": 4, "hyena": 4, "meerkat": 4,
    "mongoose": 4, "weasel": 4, "mink": 4, "chinchilla": 4, "gerbil": 4,
    "spider": 8, "scorpion": 8, "tarantula": 8, "tick": 8, "mite": 8,
    "octopus": 8,
    "crab": 10, "lobster": 10, "crayfish": 10, "shrimp": 10,
    "insect": 6, "ant": 6, "bee": 6, "wasp": 6, "beetle": 6,
    "grasshopper": 6, "butterfly": 6, "moth": 6, "fly": 6, "mosquito": 6,
    "dragonfly": 6, "cricket": 6, "cicada": 6, "termite": 6, "aphid": 6,
    "firefly": 6, "cockroach": 6, "roach": 6, "ladybug": 6, "ladybird": 6,
    "stinkbug": 6, "hornet": 6, "grasshoppers": 6,
    "mantis": 6, "mantiss": 6, "mantises": 6, "praying": 6,
    "bug": 6,
    "fish": 0, "snake": 0, "worm": 0, "leech": 0, "flatworm": 0,
    "snail": 0, "slug": 0, "jellyfish": 0, "clam": 0, "oyster": 0,
    "dolphin": 0, "whale": 0, "shark": 0, "squid": 0, "eel": 0,
    "starfish": 5, "starfishs": 5, "starfishes": 5,
}


def _leg_of(word):
    w = word.lower()
    cands = [w]
    if w.endswith("s"):
        cands.append(w[:-1])
        if w.endswith("es"):
            cands.append(w[:-2])
        if w.endswith("ies"):
            cands.append(w[:-3] + "y")
    if w.endswith("ss"):
        cands.append(w[:-1])
    for key in cands:
        if key in LEGS:
            return LEGS[key]
    return None


def _legs(task):
    t = task.lower()
    if "leg" not in t:
        return None
    t2 = re.sub(r"\d+\s*d\s*\d+", " ", t)  # remove dice notation
    tokens = re.findall(r"(\d+)\s+([a-z]+)", t2)
    if not tokens:
        return None
    total = 0
    for n, w in tokens:
        leg = _leg_of(w)
        if leg is None:
            return None  # unknown animal: let the general method handle it
        total += int(n) * leg
    return str(total)


def _coins(task):
    """Probability of exactly N heads in M fair coin flips."""
    t = task.lower()
    if "coin" not in t and "flip" not in t and "toss" not in t:
        return None
    m = re.search(r"exactly\s+(\d+)\s*(?:heads?)\s*(?:in|from|with)\s*(\d+)\s*fair\s*(?:coin\s*)?(?:flips|tosses|toss)", t)
    if not m:
        return None
    n, k = int(m.group(1)), int(m.group(2))
    if n < 0 or n > k or k > 40:
        return None
    f = Fraction(comb(k, n), 2 ** k)
    den = f.denominator
    if den & (den - 1) == 0:  # power of two -> exact decimal
        s = str(float(f))
        return s
    return "%d/%d" % (f.numerator, f.denominator)


def _dice(task):
    t = task.lower()
    if not re.search(r"\bodds\b|\bprobability\b|\bchance", t):
        return None
    m = re.search(r"\b(?:odds|probability|chance)\b", t)
    prefix = t[:m.start()] if m else t
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", prefix)
    if not dice:
        return None
    m = re.search(r"exactly\s+(\d+)", t)
    if not m:
        m = re.search(r"(\d+)\s+or\s+(higher|more|less|lower|fewer)", t)
    if not m:
        return None
    threshold = int(m.group(1))
    if len(m.groups()) > 1:
        higher = m.group(2) in ("higher", "more")
    else:
        higher = False
    dice_list = []
    for num, sides in dice:
        num, sides = int(num), int(sides)
        if sides < 1:
            return None
        dice_list.extend([sides] * num)
    total = 1
    for s in dice_list:
        total *= s
    if total > 400000 or not dice_list:
        return None
    dist = {0: 1}
    for s in dice_list:
        nxt = {}
        for sm, c in dist.items():
            for v in range(1, s + 1):
                nxt[sm + v] = nxt.get(sm + v, 0) + c
        dist = nxt
    if higher:
        fav = sum(c for sm, c in dist.items() if sm >= threshold)
    else:
        fav = sum(c for sm, c in dist.items() if sm <= threshold)
    if fav == 0:
        return "0"
    if fav == total:
        return "1"
    g = gcd(fav, total)
    return "%d/%d" % (fav // g, total // g)


# ---------- family relations ----------

def _compose(a, b):
    table = {
        "spouse": {"spouse": "spouse", "child": "child"},
        "child": {"parent": "spouse", "child": "grandchild"},
        "parent": {"spouse": "parent", "child": "sibling", "parent": "grandparent"},
        "sibling": {"parent": "parent"},
    }
    return table.get(a, {}).get(b)


_WORDS = {
    "spouse": ("husband", "wife"),
    "parent": ("father", "mother"),
    "child": ("son", "daughter"),
    "sibling": ("brother", "sister"),
    "grandparent": ("grandfather", "grandmother"),
    "grandchild": ("grandson", "granddaughter"),
}


def _gender(name, cache):
    if name in cache:
        return cache[name]
    n = name.lower()
    if n not in cache:
        cache[n] = "female" if n.endswith("a") else "male"
    return cache[n]


def _family(task, small):
    tl = task.lower()
    if "related to" not in tl:
        return None
    parents = {}
    spouses = []
    last_couple = None
    for sent in re.split(r"[.\n]", task):
        s = sent.strip()
        if not s:
            continue
        m = re.search(r"(\w+)\s+is married to\s+(\w+)", s, re.I)
        if m:
            a, b = m.group(1).capitalize(), m.group(2).capitalize()
            if {a, b} not in [set(x) for x in spouses]:
                spouses.append((a, b))
            last_couple = (a, b)
            continue
        m = re.search(r"(\w+)\s+and\s+(\w+)\s+have (?:a|one) child (?:called|named)\s+(\w+)", s, re.I)
        if m:
            a, b, c = m.group(1).capitalize(), m.group(2).capitalize(), m.group(3).capitalize()
            parents.setdefault(a, set()).add(c)
            parents.setdefault(b, set()).add(c)
            last_couple = (a, b)
            continue
        m = re.search(r"they have (?:a|one) child (?:called|named)\s+(\w+)", s, re.I)
        if m and last_couple:
            c = m.group(1).capitalize()
            for p in last_couple:
                parents.setdefault(p, set()).add(c)
            continue
        m = re.search(r"(\w+)\s+has (?:a|one) child (?:called|named)\s+(\w+)", s, re.I)
        if m:
            parents.setdefault(m.group(1).capitalize(), set()).add(m.group(2).capitalize())
    q = re.search(r"[Hh]ow is\s+(\w+)\s+related to\s+(\w+)", task)
    if not q:
        return None
    P, Q = q.group(1), q.group(2)
    if P.lower() == Q.lower():
        return None
    adj = {}

    def add(u, v, step):
        adj.setdefault(u, []).append((v, step))

    for a, b in spouses:
        add(a, b, "spouse")
        add(b, a, "spouse")
    for p, kids in parents.items():
        for c in kids:
            add(p, c, "child")
            add(c, p, "parent")
    names = set(adj) | set(parents)
    for k in list(adj):
        names |= {v for v, _ in adj[k]}
    if P not in names or Q not in names:
        return None
    result = None

    def dfs(node, steps, seen):
        nonlocal result
        if result is not None:
            return
        if node == Q and steps:
            acc = steps[0]
            for st in steps[1:]:
                acc = _compose(acc, st)
                if acc is None:
                    return
            result = acc
            return
        if len(steps) >= 3:
            return
        for nxt, st in adj.get(node, []):
            if nxt in seen:
                continue
            dfs(nxt, steps + [st], seen | {nxt})

    dfs(P, [], {P})
    if result is None or result not in _WORDS:
        return None
    g = _gender(P, _genders([P], small))
    male = g == "male"
    return _WORDS[result][0] if male else _WORDS[result][1]


def _genders(names, small):
    cache = {}
    try:
        reply = small(
            "For each name below, is it typically a male or female name?\nNames: "
            + ", ".join(names)
            + "\nReply one per line in the form 'Name: male' or 'Name: female'.",
            max_tokens=200,
        )
        for line in reply.splitlines():
            m = re.match(r"\s*[-:\d.]*\s*(\w+)\s*[:\-]\s*(male|female|man|woman|boy|girl)\b", line.strip(), re.I)
            if m:
                v = m.group(2).lower()
                cache[m.group(1).lower()] = "female" if v in ("female", "woman", "girl") else "male"
    except Exception:
        pass
    return cache


# ---------- main entry points ----------

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    budget = {"n": 0}

    def small(prompt, **kw):
        if budget["n"] >= 3:
            raise RuntimeError("small-model budget exhausted")
        budget["n"] += 1
        return env.small(prompt, **kw)

    for helper in (_arith, _popcount, _altswap, _legs, _coins, _dice):
        try:
            r = helper(task)
        except Exception:
            r = None
        if r is not None:
            return r
    try:
        fam = _family(task, small)
    except Exception:
        fam = None
    if fam is not None:
        return fam
    # General method: have the small model write a program, run it.
    for attempt in range(2):
        try:
            reply = small(
                "Write a short self-contained Python 3 program (standard library only) "
                "that COMPUTES the answer to the task below by explicit calculation "
                "(simulate / enumerate / count with code - never guess) and prints exactly "
                "the final answer as its only output line. Do not explain.\n\nTask:\n" + task +
                "\n\nReply with only a " + FENCE + "python code block.",
                max_tokens=400,
            )
            code = _code(reply)
            if code:
                r = env.python(code)
                out = (r.get("stdout") or "").strip()
                err = (r.get("stderr") or "").strip()
                if out and not err:
                    return out.splitlines()[-1].strip()
        except Exception:
            pass
    try:
        return small(task + "\n\nReply with only the final answer, nothing else.").strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method: prefer deterministic Python computation "
        "(env.python) over the weak model's mental arithmetic, and add robust "
        "fallbacks. Keep solve() using env.small at most 3 times per task.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
