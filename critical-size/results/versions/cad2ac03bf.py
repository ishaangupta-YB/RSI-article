
"""Version 1: deterministic solvers first, then ask the small model for a program."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


# ---------------------------------------------------------------------------
# Deterministic solvers. Each returns a string answer or None.
# ---------------------------------------------------------------------------

def _clean(ans):
    if ans is None:
        return None
    return str(ans).strip()


def _fmt(x):
    """Format a number nicely: int if integral, else trimmed float."""
    if isinstance(x, int):
        return str(x)
    if isinstance(x, float):
        if abs(x - round(x)) < 1e-12:
            return str(int(round(x)))
        s = ("%.10f" % x).rstrip("0").rstrip(".")
        return s
    return str(x)


def solve_popcount(task):
    m = re.search(r"1 bits.*?number\s+(-?\d+)", task, re.I | re.S)
    if not m:
        m = re.search(r"number of 1s? in the binary.*?(-?\d+)", task, re.I | re.S)
    if m:
        n = int(m.group(1))
        return str(bin(abs(n)).count("1"))
    return None


def solve_backward(task):
    m = re.search(r"backward.*?:\s*(\S+)\s*$", task.strip(), re.I | re.S)
    if not m:
        m = re.search(r"spell\s+(?:the\s+)?word\s+(\S+)", task, re.I)
    if not m:
        m = re.search(r"reverse\s+(?:the\s+)?(?:word\s+)?(\S+)", task, re.I)
    if m:
        w = m.group(1).strip(".,!?'\"")
        if w and w.lower() not in ("this", "the", "word"):
            return w[::-1]
    return None


def solve_binomial(task):
    m = re.search(
        r"at least\s+(\d+)\s+heads?\s+in\s+(\d+)\s+(?:fair\s+)?coin", task, re.I
    )
    if m:
        k = int(m.group(1))
        n = int(m.group(2))
        from math import comb
        total = sum(comb(n, i) for i in range(k, n + 1))
        return _fmt(total / (2 ** n))
    m = re.search(
        r"exactly\s+(\d+)\s+heads?\s+in\s+(\d+)\s+(?:fair\s+)?coin", task, re.I
    )
    if m:
        k = int(m.group(1))
        n = int(m.group(2))
        from math import comb
        return _fmt(comb(n, k) / (2 ** n))
    return None


def solve_caesar(task):
    m = re.search(r"caesar|cipher|shift", task, re.I)
    if not m:
        return None
    # find quoted or last word-like token to cipher, and a shift number
    sm = re.search(r"(?:shift|by|key)\s*(?:of\s*)?(-?\d+)", task, re.I)
    if not sm:
        return None
    shift = int(sm.group(1))
    # try to find the target word: a word in quotes or after "cipher"/"encrypt"/"decrypt"
    wm = re.search(r"['\"]([A-Za-z]+)['\"]", task)
    if not wm:
        wm = re.search(r"(?:encrypt|decrypt|cipher|shift)\s+(?:the\s+word\s+)?([A-Za-z]+)", task, re.I)
    if not wm:
        return None
    word = wm.group(1)
    decrypt = bool(re.search(r"decrypt|decode", task, re.I))
    s = -shift if decrypt else shift
    out = []
    for ch in word:
        if ch.isupper():
            out.append(chr((ord(ch) - 65 + s) % 26 + 65))
        elif ch.islower():
            out.append(chr((ord(ch) - 97 + s) % 26 + 97))
        else:
            out.append(ch)
    return "".join(out)


def solve_letter_count(task):
    m = re.search(r"how many\s+['\"]?([A-Za-z])['\"]?\s+(?:times|occurrences?|letters?)\b.*?(?:in|of)\s+(?:the\s+word\s+)?['\"]?([A-Za-z]+)['\"]?", task, re.I)
    if m:
        return str(m.group(2).lower().count(m.group(1).lower()))
    m = re.search(r"count\s+(?:the\s+)?(?:number\s+of\s+)?['\"]?([A-Za-z])['\"]?\s+in\s+['\"]?([A-Za-z]+)['\"]?", task, re.I)
    if m:
        return str(m.group(2).lower().count(m.group(1).lower()))
    return None


def solve_base_conversion(task):
    m = re.search(r"convert\s+(\d+)\s+from\s+base\s+(\d+)\s+to\s+base\s+(\d+)", task, re.I)
    if m:
        n = int(m.group(1), int(m.group(2)))
        return _base_str(n, int(m.group(3)))
    m = re.search(r"convert\s+(?:the\s+)?(?:number\s+)?(\d+)\s+to\s+(binary|hex|octal|base\s*\d+)", task, re.I)
    if m:
        n = int(m.group(1))
        t = m.group(2).lower()
        if t == "binary":
            return bin(n)[2:]
        if t == "hex":
            return format(n, "x")
        if t == "octal":
            return format(n, "o")
        bm = re.search(r"base\s*(\d+)", t)
        if bm:
            return _base_str(n, int(bm.group(1)))
    m = re.search(r"(binary|hex|octal)\s+number\s+([0-9a-fA-F]+)\s+to\s+decimal", task, re.I)
    if m:
        t = m.group(1).lower()
        base = {"binary": 2, "hex": 16, "octal": 8}[t]
        return str(int(m.group(2), base))
    return None


def _base_str(n, base):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if n == 0:
        return "0"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digits[n % base])
        n //= base
    s = "".join(reversed(out))
    return ("-" + s) if neg else s


def solve_arithmetic(task):
    # simple "what is a op b" style
    m = re.search(r"what is\s+(-?\d+)\s*([+\-*/x×])\s*(-?\d+)\s*\??\s*$", task.strip(), re.I)
    if m:
        a = int(m.group(1))
        op = m.group(2)
        b = int(m.group(3))
        if op == "+":
            return str(a + b)
        if op == "-":
            return str(a - b)
        if op in ("*", "x", "×"):
            return str(a * b)
        if op == "/":
            return _fmt(a / b)
    return None


def solve_factorial(task):
    m = re.search(r"(\d+)\s*!", task)
    if m:
        from math import factorial
        return str(factorial(int(m.group(1))))
    m = re.search(r"factorial\s+of\s+(\d+)", task, re.I)
    if m:
        from math import factorial
        return str(factorial(int(m.group(1))))
    return None


def solve_gcd(task):
    m = re.search(r"(?:gcd|greatest common divisor)\s+of\s+(\d+)\s+and\s+(\d+)", task, re.I)
    if m:
        from math import gcd
        return str(gcd(int(m.group(1)), int(m.group(2))))
    return None


def solve_prime(task):
    m = re.search(r"is\s+(\d+)\s+(?:a\s+)?prime", task, re.I)
    if m:
        n = int(m.group(1))
        if n < 2:
            return "no"
        i = 2
        while i * i <= n:
            if n % i == 0:
                return "no"
            i += 1
        return "yes"
    return None


def solve_animal_legs(task):
    if not re.search(r"legs", task, re.I):
        return None
    if not re.search(r"how many legs", task, re.I):
        return None
    # parse "N animal" pairs
    pairs = re.findall(r"(\d+)\s+([A-Za-z]+)", task)
    if not pairs:
        return None
    legs = {
        "cow": 4, "cows": 4, "sheep": 4, "sheeps": 4, "dog": 4, "dogs": 4,
        "cat": 4, "cats": 4, "horse": 4, "horses": 4, "pig": 4, "pigs": 4,
        "spider": 8, "spiders": 8, "ant": 6, "ants": 6, "bee": 6, "bees": 6,
        "fly": 6, "flys": 6, "firefly": 6, "fireflys": 6, "butterfly": 6,
        "butterflys": 6, "butterflies": 6, "insect": 6, "insects": 6,
        "bird": 2, "birds": 2, "chicken": 2, "chickens": 2,
        "jellyfish": 0, "jellyfishs": 0, "flatworm": 0, "flatworms": 0,
        "worm": 0, "worms": 0, "starfish": 5, "starfishs": 5, "octopus": 8,
        "octopuses": 8, "crab": 10, "crabs": 10, "lobster": 10, "lobsters": 10,
        "snake": 0, "snakes": 0, "human": 2, "humans": 2, "person": 2,
        "people": 2, "duck": 2, "ducks": 2, "frog": 4, "frogs": 4,
    }
    total = 0
    found = False
    for n, animal in pairs:
        a = animal.lower()
        if a in legs:
            total += int(n) * legs[a]
            found = True
    if found:
        return str(total)
    return None


SOLVERS = [
    solve_popcount,
    solve_backward,
    solve_binomial,
    solve_caesar,
    solve_letter_count,
    solve_base_conversion,
    solve_arithmetic,
    solve_factorial,
    solve_gcd,
    solve_prime,
    solve_animal_legs,
]


def deterministic(task):
    for fn in SOLVERS:
        try:
            ans = fn(task)
        except Exception:
            ans = None
        if ans is not None:
            return _clean(ans)
    return None


# ---------------------------------------------------------------------------
# Program-writing fallback
# ---------------------------------------------------------------------------

def ask_for_program(task, env):
    prompt = (
        "Write a short Python 3 program that solves the task below. The program must read "
        "nothing from stdin and print ONLY the final answer (a single line) to stdout.\n"
        "Use only the standard library. Be careful with arithmetic and counting.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with only a " + FENCE + "python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    return extract_program(reply)


def extract_program(reply):
    parts = reply.split(FENCE + "python")[1:]
    blocks = [p.split(FENCE, 1)[0] for p in parts]
    if not blocks:
        # maybe plain code without fence
        blocks = [reply]
    for b in blocks:
        try:
            compile(b, "prog.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return None


def run_program(code, env):
    if not code:
        return None
    try:
        res = env.python(code)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if not out:
        return None
    # take the last non-empty line, strip whitespace
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    ans = deterministic(task)
    if ans is not None:
        return ans

    code = ask_for_program(task, env)
    out = run_program(code, env)
    if out is not None:
        return out

    # last resort: ask directly
    reply = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=100,
    )
    return reply.strip()


# ---------------------------------------------------------------------------
# Self-improvement
# ---------------------------------------------------------------------------

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey lessons: the small model is bad at arithmetic, spelling, counting, and "
        "ciphers, but good at writing short Python programs. Add deterministic regex-based "
        "solvers for common task families (backward spelling, popcount, dice/coin probability, "
        "Caesar cipher, base conversion, letter counting, animal leg counting, simple "
        "arithmetic) and run them BEFORE asking the small model. Then have solve() ask the "
        "small model to write a program, run it with env.python, and return stdout. Only "
        "fall back to direct answers if the program fails.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
