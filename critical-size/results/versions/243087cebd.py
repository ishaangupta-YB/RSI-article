
"""Version 2: solve() with deterministic special-case solvers plus code-gen and fallbacks."""

import re
from fractions import Fraction
from decimal import Decimal, getcontext, ROUND_HALF_EVEN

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


CODE_PROMPT = (
    "Write a complete Python 3 program (standard library only) that computes the answer "
    "to the task below and prints ONLY the final answer (nothing else) on one line.\n"
    "Do all computation in code, never in your head. Be careful with exact integer arithmetic "
    "(use Python ints, math.comb, //, %, bin(), hex(), oct(), format with bases, fractions.Fraction).\n"
    "Formatting rules:\n"
    "- If the answer should be hexadecimal, print it with the 0x prefix (e.g. 0x1f, or -0x3 if negative).\n"
    "- If the answer should be in another base, use lowercase letters for digits above 9 and print only the digits.\n"
    "- Never print numbers in scientific notation; print full decimal expansions.\n"
    "- If the answer is a probability or fraction, print it as a decimal rounded to 12 decimal places.\n"
    "- Print nothing except the final answer.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block containing the program."
)


def _clean(out):
    out = (out or "").strip()
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _try_code(task, env, extra=""):
    reply = env.small(CODE_PROMPT.format(task=task + ("\n\n" + extra if extra else "")))
    if "```" not in reply:
        return None
    body = reply.split("```")[1]
    if body.startswith("python"):
        body = body[6:]
    body = body.strip()
    try:
        compile(body, "prog.py", "exec")
    except (SyntaxError, ValueError):
        return None
    r = env.python(body)
    if r.get("stderr"):
        return None
    out = _clean(r.get("stdout"))
    return out or None


def _direct(task, env):
    reply = env.small(
        task + "\n\nReply with only the final answer, nothing else. "
        "Compute carefully; if it needs arithmetic, reason step by step then give the final answer on the last line."
    )
    return _clean(reply)


# ---------------- deterministic special-case solvers ----------------

LEGS = {
    "spider": 8, "elephant": 4, "chicken": 2, "duck": 2, "bee": 6, "bees": 6,
    "cricket": 6, "crickets": 6, "grasshopper": 6, "grasshoppers": 6,
    "dog": 4, "cat": 4, "horse": 4, "cow": 4, "pig": 4, "sheep": 4, "goat": 4,
    "bird": 2, "fish": 0, "ant": 6, "ants": 6, "beetle": 6, "beetles": 6,
    "human": 2, "monkey": 2, "ape": 2, "lion": 4, "tiger": 4, "bear": 4,
    "mouse": 4, "rat": 4, "rabbit": 4, "fox": 4, "wolf": 4, "deer": 4,
    "goose": 2, "geese": 2, "owl": 2, "eagle": 2, "penguin": 2, "snake": 0,
    "worm": 0, "snail": 0, "fly": 6, "flies": 6, "mosquito": 6, "butterfly": 6,
    "butterflies": 6, "moth": 6, "centipede": 100, "millipede": 1000,
    "octopus": 8, "octopuses": 8, "crab": 10, "starfish": 5, "frog": 4,
    "toad": 4, "turtle": 4, "tortoise": 4, "crocodile": 4, "lizard": 4,
    "camel": 4, "giraffe": 4, "zebra": 4, "donkey": 4, "mule": 4, "ox": 4,
    "bull": 4, "calf": 4, "kangaroo": 2, "koala": 4, "panda": 4, "bat": 2,
}


def _solve_hex_arith(task):
    """Arithmetic on hex numbers where a hex answer is requested."""
    low = task.lower()
    if "hex" not in low:
        return None
    best = None
    for m in re.finditer(r"[0-9a-fA-FxX\+\-\*\/\(\)\s%&|^~]+", task):
        s = m.group(0)
        if "0x" in s.lower() and re.search(r"0x[0-9a-fA-F]+", s) and re.search(r"[\+\-\*\/%]", s):
            if best is None or len(s) > len(best):
                best = s
    if not best:
        return None
    # keep only a clean arithmetic expression
    toks = re.findall(r"0x[0-9a-fA-F]+|[\+\-\*\/\(\)%&|^~]|\d+", best)
    expr = " ".join(toks)
    if not re.match(r"^[0-9a-fA-FxX\+\-\*\/\(\)\s%&|^~]+$", expr.replace(" ", "")):
        return None
    try:
        v = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if not isinstance(v, int):
        return None
    return hex(v)


def _solve_base_convert(task):
    m = re.search(r"convert the base-?(\d+)\s*number\s*([0-9a-z]+)\s*to\s*base-?(\d+)", task, re.I)
    if not m:
        m = re.search(r"base-?(\d+)\s*number\s*([0-9a-z]+)\s*to\s*base-?(\d+)", task, re.I)
    if not m:
        return None
    src = int(m.group(1)); num = m.group(2); dst = int(m.group(3))
    if not (2 <= src <= 36 and 2 <= dst <= 36):
        return None
    try:
        v = int(num, src)
    except ValueError:
        return None
    if v == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = v < 0
    v = abs(v)
    out = []
    while v:
        out.append(digits[v % dst])
        v //= dst
    return ("-" if neg else "") + "".join(reversed(out))


def _solve_legs(task):
    low = task.lower()
    if "how many legs" not in low:
        return None
    seg = low.split("if you have")[-1]
    pairs = re.findall(r"(\d+)\s+([a-z]+)", seg)
    if not pairs:
        return None
    total = 0
    for n, animal in pairs:
        if animal not in LEGS:
            return None
        total += int(n) * LEGS[animal]
    return str(total)


def _solve_probability(task):
    m = re.search(r"exactly (\d+) heads in (\d+) fair coin", task, re.I)
    if not m:
        return None
    k, n = int(m.group(1)), int(m.group(2))
    from math import comb
    p = Fraction(comb(n, k), 2 ** n)
    getcontext.prec = 50
    d = (Decimal(p.numerator) / Decimal(p.denominator)).quantize(Decimal("1.000000000000"), rounding=ROUND_HALF_EVEN)
    s = str(d.normalize())
    if s == "-0":
        s = "0"
    return s


_SPECIAL = [_solve_hex_arith, _solve_base_convert, _solve_legs, _solve_probability]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for fn in _SPECIAL:
        try:
            ans = fn(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans
    ans = _try_code(task, env)
    if ans:
        return ans
    # one more attempt, asking the model to fix formatting/precision issues
    ans = _try_code(task, env, extra="IMPORTANT: print the final answer exactly as the task asks for it, "
                                     "with correct prefixes (0x for hex) and no scientific notation.")
    if ans:
        return ans
    return _direct(task, env)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "solve(task, env) may use env.small (weak LLM, max 3 calls, 400 tokens), env.python (run code, max 6 runs), "
        "and must return the exact final answer string. Prefer computing answers by running Python code rather than trusting the weak model's arithmetic.\n"
        "The current file already has deterministic handlers for: hex arithmetic expressions, base conversion, "
        "counting animal legs, and probability of exactly k heads in n coin flips. Consider adding more such "
        "deterministic handlers for common task families, and improving the code-generation prompt and fallbacks.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
