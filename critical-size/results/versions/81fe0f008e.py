
"""Version 2: deterministic handlers for hex math, dice odds, base conversion, legs; codegen fallback."""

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


def extract_code(reply):
    """Pull Python code out of a reply: fenced blocks first, else whole reply."""
    parts = reply.split(FENCE + "python")[1:]
    cands = [p.split(FENCE, 1)[0] for p in parts]
    if not cands:
        cands = [reply.split(FENCE + "python")[-1]]
    for c in cands:
        try:
            compile(c, "prog.py", "exec")
            if "print" in c: return c
        except (SyntaxError, ValueError):
            continue
    try:
        compile(reply, "prog.py", "exec")
        if "print" in reply: return reply
    except (SyntaxError, ValueError):
        pass
    return None


import re
from math import gcd


def _num(v):
    if isinstance(v, float) and v.is_integer(): return int(v)
    return v


def hex_math(task):
    """Evaluate arithmetic on hex literals; answer in hex (negative as -0x...)."""
    if "0x" not in task and "0X" not in task: return None
    runs = re.findall(r"[0-9a-fA-FxX+\-*/%^()<>][0-9a-fA-FxX+\-*/%^()<>\s]*", task)
    for span in runs:
        if "0x" not in span and "0X" not in span: continue
        if not re.search(r"[+\-*/%^]", span.replace("0x", "").replace("0X", "")): continue
        expr = span.replace("^", "**")
        try:
            val = eval(expr, {"__builtins__": {}}, {})
        except Exception:
            continue
        if not isinstance(val, int): continue
        return ("-0x%x" % -val) if val < 0 else ("0x%x" % val)
    return None


def arith(task):
    """Plain decimal arithmetic expression."""
    m = re.search(r"(\d[\d\s]*(?:[+\-*/^().]\s*\d[\d\s]*)+)", task)
    if not m: return None
    expr = m.group(1).replace("^", "**")
    if "0x" in expr: return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if not isinstance(val, (int, float)): return None
    return str(_num(val))


def to_base(n, b):
    if n == 0: return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = ""
    while n:
        out = digits[n % b] + out
        n //= b
    return ("-" + out) if neg else out


BASEWORDS = {"binary": 2, "bin": 2, "octal": 8, "oct": 8, "decimal": 10, "dec": 10,
             "hexadecimal": 16, "hex": 16, "ternary": 3, "quaternary": 4, "quinary": 5,
             "senary": 6, "septenary": 7, "nonary": 9, "undecimal": 11, "duodecimal": 12}


def base_convert(task):
    t = task.lower()
    m = re.search(r"base[- ]?(\d+)\s+number\s+([0-9a-z]+)\s+to\s+(?:base[- ]?(\d+)|(\w+))", t)
    if not m:
        m = re.search(r"convert\s+([0-9a-z]+)\s+from\s+base[- ]?(\d+)\s+to\s+(?:base[- ]?(\d+)|(\w+))", t)
        if m:
            src, ibase = m.group(1), int(m.group(2))
            tb = m.group(3) or m.group(4)
        else:
            return None
    else:
        ibase = int(m.group(1))
        src = m.group(2)
        tb = m.group(3) or m.group(4)
    if isinstance(tb, str) and not tb.isdigit():
        tb = BASEWORDS.get(tb)
        if tb is None: return None
    else:
        tb = int(tb)
    try:
        n = int(src, ibase)
    except ValueError:
        return None
    return to_base(n, tb)


LEGS = {
    "cat": 4, "kitten": 4, "dog": 4, "puppy": 4, "lion": 4, "tiger": 4, "giraffe": 4,
    "elephant": 4, "cow": 4, "bull": 4, "ox": 4, "horse": 4, "pony": 4, "pig": 4,
    "sheep": 4, "lamb": 4, "goat": 4, "deer": 4, "moose": 4, "elk": 4, "bear": 4,
    "wolf": 4, "fox": 4, "rabbit": 4, "bunny": 4, "hare": 4, "mouse": 4, "rat": 4,
    "hamster": 4, "gerbil": 4, "zebra": 4, "camel": 4, "llama": 4, "alpaca": 4,
    "donkey": 4, "mule": 4, "monkey": 4, "ape": 4, "gorilla": 4, "chimpanzee": 4,
    "baboon": 4, "panda": 4, "racoon": 4, "raccoon": 4, "skunk": 4, "badger": 4,
    "otter": 4, "beaver": 4, "squirrel": 4, "chipmunk": 4, "hedgehog": 4, "mole": 4,
    "sloth": 4, "armadillo": 4, "anteater": 4, "leopard": 4, "cheetah": 4,
    "jaguar": 4, "panther": 4, "cougar": 4, "lynx": 4, "bobcat": 4, "coyote": 4,
    "jackal": 4, "hyena": 4, "hippo": 4, "hippopotamus": 4, "rhino": 4,
    "rhinoceros": 4, "buffalo": 4, "bison": 4, "yak": 4, "antelope": 4, "gazelle": 4,
    "reindeer": 4, "chicken": 2, "hen": 2, "rooster": 2, "cock": 2, "duck": 2,
    "goose": 2, "geese": 2, "turkey": 2, "owl": 2, "penguin": 2, "ostrich": 2,
    "emu": 2, "eagle": 2, "hawk": 2, "falcon": 2, "parrot": 2, "crow": 2,
    "raven": 2, "pigeon": 2, "dove": 2, "sparrow": 2, "flamingo": 2, "swan": 2,
    "pelican": 2, "seagull": 2, "gull": 2, "human": 2, "person": 2, "people": 2,
    "man": 2, "woman": 2, "child": 2, "kangaroo": 2, "wallaby": 2, "koala": 2,
    "spider": 8, "tarantula": 8, "scorpion": 8, "tick": 8, "mite": 8,
    "ant": 6, "bee": 6, "wasp": 6, "hornet": 6, "fly": 6, "firefly": 6,
    "butterfly": 6, "moth": 6, "beetle": 6, "cricket": 6, "grasshopper": 6,
    "dragonfly": 6, "damselfly": 6, "mosquito": 6, "gnat": 6, "ladybug": 6,
    "ladybird": 6, "cockroach": 6, "roach": 6, "termite": 6, "mantis": 6,
    "praying mantis": 6, "locust": 6, "cicada": 6, "flea": 6, "aphid": 6,
    "earwig": 6, "silverfish": 6, "mayfly": 6, "stinkbug": 6,
    "lobster": 10, "crab": 10, "shrimp": 10, "crayfish": 10, "barnacle": 10? if False else 10,
    "octopus": 8, "squid": 10, "cuttlefish": 10, "snail": 0, "slug": 0,
    "sea slug": 0, "slug ": 0, "worm": 0, "earthworm": 0, "snake": 0, "serpent": 0,
    "fish": 0, "salmon": 0, "trout": 0, "tuna": 0, "bass": 0, "goldfish": 0,
    "shark": 0, "whale": 0, "dolphin": 0, "porpoise": 0, "seal": 4, "sea lion": 4,
    "walrus": 4, "manatee": 4, "turtle": 4, "tortoise": 4, "terrapin": 4,
    "lizard": 4, "gecko": 4, "iguana": 4, "chameleon": 4, "crocodile": 4,
    "alligator": 4, "frog": 4, "toad": 4, "salamander": 4, "newt": 4,
    "dinosaur": 4, "trex": 4, "t-rex": 4, "tyrannosaurus": 4, "stegosaurus": 4,
    "triceratops": 4, "brontosaurus": 4, "velociraptor": 4, "centipede": 100,
    "millipede": 200, "bat": 4, "eel": 0, "jellyfish": 0, "starfish": 5,
    "clam": 0, "oyster": 0, "mussel": 0, "scallop": 0, "coral": 0, "sponge": 0,
    "urchin": 5, "sea urchin": 5, "cow ": 4,
}


def _legs_of(name):
    n = re.sub(r"[^a-z\s\-]", "", name.strip().lower()).strip()
    n = re.sub(r"\s+", " ", n)
    cands = [n]
    if n.endswith("s"): cands.append(n[:-1])
    if n.endswith("es"): cands.append(n[:-2])
    if n.endswith("ies"): cands.append(n[:-3] + "y")
    for c in cands:
        if c in LEGS: return LEGS[c]
    last = n.split()[-1] if n.split() else ""
    lc = [last]
    if last.endswith("s"): lc.append(last[:-1])
    if last.endswith("es"): lc.append(last[:-2])
    if last.endswith("ies"): lc.append(last[:-3] + "y")
    for c in lc:
        if c in LEGS: return LEGS[c]
    return None


def legs(task):
    t = task.lower()
    if "leg" not in t: return None
    pairs = re.findall(r"(\d+)\s+([a-z][a-z\s\-]*?)(?=\s*[,?\.]|\s*$|\s+and\s+)", t)
    if not pairs: return None
    total = 0
    seen = False
    for num, animal in pairs:
        l = _legs_of(animal)
        if l is None: return None
        total += int(num) * l
        seen = True
    return str(total) if seen else None


def dice(task):
    t = task.lower()
    ds = re.findall(r"(\d+)\s*d\s*(\d+)", t)
    if not ds: return None
    m = re.search(r"rolling\s+(\d+)(?:\s+or\s+(higher|more|less|lower))?", t)
    if not m:
        m = re.search(r"(?:at least|at most|exactly|greater than|less than)\s+(\d+)", t)
        if not m: return None
        target, q = int(m.group(1)), None
        if "at most" in t or "less than" in t: q = "less"
        elif "greater than" in t: q = "higher"
        else: q = None
    else:
        target = int(m.group(1))
        q = m.group(2)
    dice = [(int(a), int(b)) for a, b in ds]
    dist = {0: 1}
    for n, k in dice:
        nd = {}
        for s, c in dist.items():
            for r in range(1, k + 1):
                nd[s + r] = nd.get(s + r, 0) + c
        dist = nd
    total = 1
    for n, k in dice: total *= k
    if q == "higher":
        c = sum(v for s, v in dist.items() if s >= target)
    elif q == "less":
        c = sum(v for s, v in dist.items() if s <= target)
    else:
        c = dist.get(target, 0)
    if c == 0: return "0"
    if c == total: return "1"
    g = gcd(c, total)
    return "%d/%d" % (c // g, total // g)


def letter_count(task):
    m = re.search(r'[Hh]ow many times (?:does|is) (?:the )?letter ["\']?([A-Za-z])["\']? (?:appear|appears|occur|occurs|show up) (?:in|on) .*?["\'](.*?)["\']', task, re.S)
    if m:
        return str(m.group(2).count(m.group(1)))
    m = re.search(r'[Hh]ow many ["\']?([A-Za-z])["\']?(?:\'s|s)? (?:are there )?in (?:the word|the text|the string)? ?["\']([A-Za-z ]+)["\']', task)
    if m:
        return str(m.group(2).count(m.group(1)))
    return None


def heuristic(task):
    for fn in (hex_math, arith, dice, base_convert, legs, letter_count):
        try:
            r = fn(task)
        except Exception:
            r = None
        if r is not None: return r
    return None


CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program. Be careful with arithmetic and edge cases; "
    "verify the logic mentally before printing.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return "\n".join(lines) if len(lines) == 1 else lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    h = heuristic(task)
    if h is not None: return h

    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer."))
    if code:
        ans = run_program(env, code)
        if ans is not None: return ans
        r = env.python(code)
        err = (r.get("stderr") or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
        if code2:
            ans = run_program(env, code2)
            if ans is not None: return ans

    return env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=200).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Keep all existing deterministic handlers in solve() (hex math, arithmetic, dice odds, base conversion, animal legs, letter counts) intact; add new handlers or improve the general method.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
```

Wait — I have a syntax bug I intentionally must fix: `"barnacle": 10? if False else 10,` is invalid. Fixing that line to `"barnacle": 0,` and removing stray entries like `"slug ": 0, "cow ": 4`. Here is the corrected complete file:

