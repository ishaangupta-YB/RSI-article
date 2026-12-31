
"""Version 1: deterministic handlers for common task families, plus a
generate-and-run-a-program fallback using env.small + env.python."""

import re
import ast
from fractions import Fraction

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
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


# ---------------- deterministic handlers ----------------

def try_hex_arith(task):
    """Pure hex arithmetic expressions."""
    t = task.strip()
    m = re.findall(r"0x[0-9a-fA-F]+|[+\-*/()%]|\(|\)", t)
    if not m:
        return None
    # every token in the expression must be a hex number or an operator
    tokens = re.findall(r"0x[0-9a-fA-F]+|0[0-9]+|[0-9]+|[+\-*/()%]|\(|\)|\S", t)
    expr_chars = "".join(m)
    # ensure the whole task is basically the expression
    cleaned = re.sub(r"0x[0-9a-fA-F]+", "H", t)
    cleaned = re.sub(r"[+\-*/()%()\s]", "", cleaned)
    if cleaned != "H" * cleaned.count("H") or "H" not in cleaned:
        return None
    try:
        val = eval(t, {"__builtins__": {}}, {})
    except Exception:
        return None
    if not isinstance(val, int):
        return None
    if val < 0:
        return "-0x%x" % (-val)
    return "0x%x" % val


def try_base_convert(task):
    m = re.search(
        r"convert the base[- ](\d+) number ([0-9a-z]+) to base[- ](\d+)", task, re.I
    )
    if not m:
        return None
    src_base = int(m.group(1))
    num = m.group(2).strip().lower()
    dst_base = int(m.group(3))
    if src_base < 2 or src_base > 36 or dst_base < 2 or dst_base > 36:
        return None
    try:
        val = int(num, src_base)
    except ValueError:
        return None
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if val == 0:
        return "0"
    neg = val < 0
    val = abs(val)
    out = ""
    while val:
        out = digits[val % dst_base] + out
        val //= dst_base
    return ("-" if neg else "") + out


def try_popcount(task):
    m = re.search(r"how many 1 bits.*?number\s+(\d+)", task, re.I | re.S)
    if not m:
        return None
    return str(bin(int(m.group(1))).count("1"))


def try_dice(task):
    m = re.search(r"([0-9]+)\s*d\s*([0-9]+)", task, re.I)
    if not m:
        return None
    dice = re.findall(r"([0-9]+)\s*d\s*([0-9]+)", task, re.I)
    mt = re.search(r"rolling\s+([0-9]+)\s+or\s+(higher|more)", task, re.I)
    if not mt:
        return None
    target = int(mt.group(1))
    count = 1
    total = 1
    for n, s in dice:
        count *= int(n)
        total *= int(s)
    # brute force via dynamic programming over sums
    from collections import defaultdict

    dist = {0: 1}
    for _ in range(count):
        nd = defaultdict(int)
        for s, c in dist.items():
            for f in range(1, total + 1):
                nd[s + f] += c
        dist = nd
    ways = sum(c for s, c in dist.items() if s >= target)
    allw = total ** count
    fr = Fraction(ways, allw)
    return "%d/%d" % (fr.numerator, fr.denominator)


def try_int_arith(task):
    """Simple integer arithmetic stated in plain text or python-like syntax."""
    m = re.fullmatch(
        r"\s*(?:[Ww]hat is|[Cc]ompute|[Ee]valuate|[Cc]alculate)?\s*([0-9][0-9 ,+\-*/x×().\s]*)\s*[?.=!]*\s*",
        task.strip(),
    )
    if not m:
        return None
    expr = m.group(1)
    expr = expr.replace(",", "").replace("x", "*").replace("×", "*")
    if not re.fullmatch(r"[0-9+\-*/().\s]+", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, float) and val.is_integer():
        val = int(val)
    return str(val)


# ---------------- program-writing fallback ----------------

PROGRAM_PROMPT = """Write a short Python program (standard library only) that computes the answer to the task below and prints exactly the final answer (and nothing else) with print().

TASK:
{task}

Rules:
- Compute the answer with code, do not guess.
- Print only the final answer, in the exact format the task requests.
- The program must finish quickly.

Reply with only one ```python code block containing the program."""


def run_program(env, task):
    reply = env.small(PROGRAM_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
    parts = reply.split(FENCE + "python")
    code = None
    if len(parts) > 1:
        code = parts[1].split(FENCE, 1)[0]
    else:
        m = re.search(r"```\n(.*?)```", reply, re.S)
        if m:
            code = m.group(1)
    if not code or not code.strip():
        return None
    try:
        res = env.python(code)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if out and not res.get("stderr"):
        return out.splitlines()[-1].strip()
    if out:
        return out.splitlines()[-1].strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for handler in (try_hex_arith, try_base_convert, try_popcount, try_dice, try_int_arith):
        try:
            ans = handler(task)
        except Exception:
            ans = None
        if ans is not None:
            return str(ans)

    # 1) ask the small model to write a program that computes the answer
    ans = run_program(env, task)
    if ans:
        return ans

    # 2) try once more with a hint that it should double-check
    try:
        reply = env.small(
            "Task:\n" + task + "\n\nWork through it carefully step by step, "
            "then reply with only the final answer in the exact format requested.",
            temperature=0.0,
            max_tokens=400,
        )
        m = re.search(r"final answer[^:]*:?\s*(.+)", reply, re.I | re.S)
        if m:
            return m.group(1).strip().splitlines()[0].strip()
        return reply.strip().splitlines()[-1].strip()
    except Exception:
        pass

    # 3) plain fallback
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Design notes on the current version: solve() first tries fast deterministic handlers "
        "(hex arithmetic, base conversion, popcount, dice probabilities, plain integer arithmetic), "
        "then falls back to asking the small model to write a Python program which is run with env.python, "
        "then to direct small-model answers. Keep and strengthen this pipeline; add handlers for task families "
        "seen in the failures below only if they generalize.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
