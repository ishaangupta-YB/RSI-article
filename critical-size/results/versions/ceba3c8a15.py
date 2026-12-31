
"""Version 3: deterministic handlers for more task families (list reversal,
binomial probability, hex, arithmetic, alternating swaps, animal legs), then
small-model-written programs with one fix retry, then a structured direct
answer fallback that asks the model to reason and emit 'ANSWER: ...'."""

import re
import math
from fractions import Fraction
from decimal import Decimal, getcontext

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
    """Pull a Python program out of a small-model reply (first fenced block that compiles)."""
    parts = reply.split(FENCE)
    blocks = []
    for i in range(1, len(parts), 2):
        b = parts[i]
        if b[:6] == "python":
            b = b[6:]
            if b[:1] == "3": b = b[1:]
        blocks.append(b.strip())
    if not blocks:
        blocks = [reply.strip()]
    for b in blocks:
        try:
            compile(b, "task.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "print" in b:
            return b
    return blocks[0]


# ---------------- deterministic handlers ----------------

def reverse_list_handler(task):
    """'Reverse this list of words: a, b, c' -> 'c, b, a'."""
    m = re.search(r"reverse\s+this\s+list\s+of\s+(words?|items?|names?)\s*:\s*(.+)", task, re.I | re.S)
    if not m:
        return None
    items = [x.strip() for x in m.group(2).strip().rstrip(".").split(",")]
    items = [x for x in items if x]
    if len(items) < 2:
        return None
    return ", ".join(reversed(items))


def hex_handler(task):
    """Tasks asking for a hex value of an expression of hex literals."""
    if not re.search(r"hex", task, re.I):
        return None
    lines = [l for l in task.splitlines() if "0x" in l]
    expr = " ".join(lines)
    if not expr or not re.fullmatch(r"[\dxX+\-><()&|^~\s]+", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
        return hex(int(val))
    except Exception:
        return None


def arith_handler(task):
    """Task that is (or reduces to) a plain integer arithmetic expression."""
    t = task.strip().rstrip("?").strip()
    t = re.sub(r"^(what is|calculate|compute|evaluate|solve)\s*", "", t, flags=re.I)
    t = t.strip()
    if re.fullmatch(r"[-+0-9().*/%\s]+", t) and re.search(r"\d", t) and re.search(r"[-+*/%]", t):
        try:
            v = eval(t, {"__builtins__": {}}, {})
            if isinstance(v, int) or (isinstance(v, float) and v.is_integer()):
                return str(int(v))
        except Exception:
            return None
    return None


def alternating_handler(task):
    """Minimum swaps to make a binary string alternating."""
    if "alternat" not in task.lower() or "swap" not in task.lower():
        return None
    m = re.findall(r"[01]{4,}", task)
    if not m:
        return None
    s = m[-1]
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    if abs(ones - zeros) > 1:
        return "-1"
    def mis(pat_start):
        want1 = set(range(pat_start, n, 2))
        return sum(1 for i, ch in enumerate(s) if ch == "1" and i not in want1)
    if n % 2 == 0:
        return str(min(mis(0), mis(1)))
    return str(mis(0) if ones > zeros else mis(1))


def probability_handler(task):
    """Binomial coin-flip probability: 'exactly k heads in n fair coin flips'."""
    if not re.search(r"probabilit", task, re.I):
        return None
    if not re.search(r"coin|flip", task, re.I):
        return None
    m = re.search(r"exactly\s+(\d+)\s+heads?\s+in\s+(\d+)", task, re.I)
    if not m:
        return None
    k, n = int(m.group(1)), int(m.group(2))
    if k > n:
        return None
    frac = Fraction(math.comb(n, k), 2 ** n)
    # exact decimal expansion (denominator is a power of two)
    getcontext().prec = 60
    d = Decimal(frac.numerator) / Decimal(frac.denominator)
    s = format(d.normalize(), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


LEGS = {
    "cow": 4, "dog": 4, "cat": 4, "lion": 4, "tiger": 4, "elephant": 4,
    "horse": 4, "sheep": 4, "goat": 4, "pig": 4, "deer": 4, "bear": 4,
    "fox": 4, "wolf": 4, "rabbit": 4, "mouse": 4, "rat": 4, "chicken": 2,
    "duck": 2, "bird": 2, "owl": 2, "penguin": 2, "person": 2, "human": 2,
    "mantis": 6, "grasshopper": 6, "ant": 6, "bee": 6, "beetle": 6,
    "insect": 6, "spider": 8, "crab": 8, "scorpion": 8, "starfish": 5,
    "snake": 0, "fish": 0, "worm": 0, "lizard": 4, "turtle": 4, "frog": 4,
}

def singular(w):
    for suf, rep in (("ies", "y"), ("ves", "f"), ("es", ""), ("s", "")):
        if w.endswith(suf) and len(w) > len(suf) + 1:
            return w[:-len(suf)] + rep
    return w

def legs_handler(task):
    """Count total legs for a list of animals."""
    if not re.search(r"legs?", task, re.I):
        return None
    if not re.search(r"(\d+)\s+[a-z]+s", task.lower()):
        return None
    total = 0
    for num, animal in re.findall(r"(\d+)\s+([a-z]+)", task.lower()):
        key = animal if animal in LEGS else singular(animal)
        if key not in LEGS:
            return None
        total += int(num) * LEGS[key]
    return str(total)


def run_handlers(task):
    for h in (reverse_list_handler, hex_handler, arith_handler,
              alternating_handler, probability_handler, legs_handler):
        try:
            r = h(task)
        except Exception:
            r = None
        if r is not None:
            return r
    return None


# ---------------- output cleaning ----------------

def clean(out, task):
    lines = [l.strip() for l in (out or "").splitlines() if l.strip()]
    if not lines:
        return ""
    if len(lines) == 1:
        line = lines[0]
    else:
        nums = [l for l in lines if re.fullmatch(r"-?\d+(\.\d+)?", l)]
        line = nums[-1] if nums else lines[-1]
    if re.fullmatch(r"-?0x[0-9a-fA-F]+", line):
        return line
    if re.search(r"hex", task, re.I) and re.fullmatch(r"-?\d+", line):
        return hex(int(line))
    if re.fullmatch(r"-?\d+(\.\d+)?", line):
        return line
    if re.search(r"how many|total|count|number of|sum of|average|probability", task, re.I):
        nums = re.findall(r"-?\d+/\d+|-?\d+\.?\d*", line)
        if nums:
            return nums[-1]
    return line


# ---------------- LLM paths ----------------

def program_prompt(task):
    return (
        "Write a complete, self-contained Python 3 program (standard library only) "
        "that computes the final answer to the task below and prints exactly that "
        "answer and nothing else: no labels, no explanation, no extra text. The "
        "program must print the answer in the exact format the task requests.\n"
        "Important:\n"
        "- Read the task very carefully; quote every number and condition from it "
        "into your code. Do not skip or misread any part of the problem.\n"
        "- Do the actual computation in code (do not hard-code a value you "
        "calculated in your head).\n"
        "- If the task is a word problem, first work out exactly what numbers and "
        "operations are needed, then code them. Watch for phrases like 'twice that "
        "number', 'half as many', 'in total'.\n"
        "- If the task is not computational, just print the answer as a string "
        "literal.\n\nTask: " + task
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    direct = run_handlers(task)
    if direct is not None:
        return direct

    code = extract_code(env.small(program_prompt(task), max_tokens=400))
    for attempt in range(2):
        if not code:
            break
        run = env.python(code)
        out = (run.get("stdout") or "").strip()
        err = (run.get("stderr") or "").strip()
        if out and not err:
            ans = clean(out, task)
            if ans:
                return ans
        if attempt == 0:
            fix = (
                "The following Python program is supposed to print the final answer "
                "to a task, but it fails, prints nothing, or prints the wrong value. "
                "Fix it. Re-read the task and double-check that every number and "
                "condition from the task is correctly used in the code.\n\nProgram:\n"
                + code + "\n\nError/output:\n" + (err or "(empty)")
                + "\n\nTask it must answer: " + task
                + "\n\nReply with the corrected complete program in one "
                + FENCE + "python code block."
            )
            code = extract_code(env.small(fix, max_tokens=400))
    # Fallback: ask the small model directly, letting it reason briefly.
    reply = env.small(
        task + "\n\nSolve this step by step in at most a few short lines, then on "
        "the LAST line write exactly 'ANSWER: ' followed by the final answer: a "
        "single number or very short phrase, in the exact format the task requests "
        "(e.g. comma-separated with spaces after commas if asked).",
        system="You are an accurate problem solver. Reason briefly, then give the "
               "final value on the last line as 'ANSWER: <value>'."
    )
    m = re.search(r"ANSWER:\s*(.+)", reply or "")
    if m:
        return m.group(1).strip()
    return (reply or "").strip().splitlines()[-1].strip() if (reply or "").strip() else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
