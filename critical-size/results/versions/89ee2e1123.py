
"""Self-improving agent: solve() uses deterministic solvers when possible,
then asks the small model to write a Python program that computes the answer,
falling back to answering directly. improve() rewrites the file."""
import re
import math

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

def _arith(task):
    """Evaluate a pure arithmetic / bitwise expression task."""
    s = task.strip()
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
    if not isinstance(v, int):
        return None
    if "0x" in s.lower():
        return hex(v) if v >= 0 else "-0x%x" % -v
    return str(v)


def _popcount(task):
    m = re.search(r"how many (?:1 |one |set )?bits.*?(?:number|of)\s+(0x[0-9a-fA-F]+|\d+)", task, re.S | re.I)
    if not m:
        return None
    n = int(m.group(1), 0)
    return str(bin(n).count("1"))


LEGS = {
    "human": 2, "man": 2, "woman": 2, "person": 2, "bird": 2, "chicken": 2,
    "duck": 2, "goose": 2, "swan": 2, "owl": 2, "crow": 2, "eagle": 2,
    "hawk": 2, "penguin": 2, "ostrich": 2, "bat": 2, "monkey": 2, "ape": 2,
    "gorilla": 2, "chimpanzee": 2, "kangaroo": 2, "frog": 2, "toad": 2,
    "dog": 4, "cat": 4, "horse": 4, "cow": 4, "pig": 4, "sheep": 4,
    "goat": 4, "mouse": 4, "rat": 4, "rabbit": 4, "deer": 4, "elephant": 4,
    "lion": 4, "tiger": 4, "bear": 4, "fox": 4, "wolf": 4, "lizard": 4,
    "crocodile": 4, "turtle": 4, "donkey": 4, "zebra": 4, "giraffe": 4,
    "camel": 4, "hamster": 4, "ferret": 4, "otter": 4, "badger": 4,
    "spider": 8, "scorpion": 8, "tarantula": 8, "tick": 8, "mite": 8,
    "octopus": 8, "crab": 10, "lobster": 10, "crayfish": 10, "shrimp": 10,
    "insect": 6, "ant": 6, "bee": 6, "wasp": 6, "beetle": 6,
    "grasshopper": 6, "butterfly": 6, "moth": 6, "fly": 6, "mosquito": 6,
    "dragonfly": 6, "cricket": 6, "cicada": 6, "termite": 6, "aphid": 6,
    "bug": 6, "fish": 0, "snake": 0, "worm": 0, "leech": 0, "flatworm": 0,
    "snail": 0, "slug": 0, "jellyfish": 0, "clam": 0, "oyster": 0,
    "dolphin": 0, "whale": 0, "shark": 0, "starfish": 5,
}


def _legs(task):
    t = task.lower()
    if "legs" not in t:
        return None
    t2 = re.sub(r"\d+\s*d\s*\d+", " ", t)  # remove dice notation
    tokens = re.findall(r"(\d+)\s+([a-z]+)", t2)
    if not tokens:
        return None
    total = 0
    for n, w in tokens:
        for key in (w, w[:-1] if w.endswith("s") else w + "s"):
            if key in LEGS:
                total += int(n) * LEGS[key]
                break
        else:
            return None  # unknown animal: let the general method handle it
    return str(total)


def _dice(task):
    t = task.lower()
    if not re.search(r"\bodds\b|\bprobability\b|fraction", t):
        return None
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", t)
    if not dice:
        return None
    m = re.search(r"(\d+)\s+or\s+(higher|more|less|lower|fewer)", t)
    if not m:
        return None
    threshold = int(m.group(1))
    higher = m.group(2) in ("higher", "more")
    dice_list = []
    for num, sides in dice:
        num, sides = int(num), int(sides)
        if sides < 1:
            return None
        dice_list.extend([sides] * num)
    total = 1
    for s in dice_list:
        total *= s
    if total > 200000 or not dice_list:
        return None
    dist = {0: 1}
    for s in dice_list:
        nxt = {}
        for sm, c in dist.items():
            for v in range(1, s + 1):
                nxt[sm + v] = nxt.get(sm + v, 0) + c
        dist = nxt
    fav = sum(c for sm, c in dist.items() if (sm >= threshold if higher else sm <= threshold))
    if fav == 0:
        return "0"
    if fav == total:
        return "1"
    g = math.gcd(fav, total)
    return "%d/%d" % (fav // g, total // g)


# ---------- main entry points ----------

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for helper in (_arith, _popcount, _legs, _dice):
        try:
            r = helper(task)
        except Exception:
            r = None
        if r is not None:
            return r
    # General method: have the small model write a program, run it.
    for _ in range(2):
        try:
            reply = env.small(
                "Write a short self-contained Python 3 program (standard library only) "
                "that computes the answer to the task below and prints exactly the final "
                "answer as its only output line. Do not explain.\n\nTask:\n" + task +
                "\n\nReply with only a " + FENCE + "python code block.",
                max_tokens=400,
            )
            code = _code(reply)
            if code:
                r = env.python(code)
                out = (r.get("stdout") or "").strip()
                if out and not (r.get("stderr") or "").strip():
                    return out.splitlines()[-1].strip()
        except Exception:
            pass
    try:
        return env.small(task + "\n\nReply with only the final answer, nothing else.").strip()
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
