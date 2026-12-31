
"""Version 2: solve() first tries deterministic pattern handlers (reversal,
base conversion, dice odds, arithmetic), then generated programs, then a
direct answer. improve() trial-tests the candidate before accepting it."""

import itertools
import re
from fractions import Fraction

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


def _code_block(reply):
    """Pull Python source out of a model reply: prefer a fenced block, else the whole text."""
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
        return part.split(FENCE, 1)[0].strip()
    if FENCE in reply:
        part = reply.split(FENCE, 1)[1]
        return part.split(FENCE, 1)[0].strip()
    return reply.strip()


def _clean(text):
    """Trim a direct answer down to something comparable."""
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else text.strip()


# ---------------------------------------------------------------- handlers


def _to_base(n, b):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if n == 0:
        return "0"
    neg = n < 0
    n = abs(n)
    out = ""
    while n:
        out = digits[n % b] + out
        n //= b
    return ("-", "")[neg] + out


def _base_conv(task):
    t = task.lower()
    if "base" not in t and "binary" not in t and "hex" not in t:
        return None
    named = {
        "hexadecimal": 16, "binary": 2, "ternary": 3, "quaternary": 4,
        "quinary": 5, "senary": 6, "septenary": 7, "octal": 8,
        "nonary": 9, "decimal": 10, "duodecimal": 12,
    }
    src = None
    for name, b in named.items():
        if name in t:
            src = b
            break
    m = re.search(r"from\s+base\s*-?\s*(\d+)", t)
    if m:
        src = int(m.group(1))
    mt = re.search(r"to\s+base\s*-?\s*(\d+)", t)
    if not mt:
        return None
    tgt = int(mt.group(1))
    if tgt < 2 or tgt > 36:
        return None
    mn = re.search(r"number\s+([0-9a-z]+)", t)
    if not mn or not any(c.isdigit() for c in mn.group(1)):
        mn = re.search(r"([0-9a-z]+)\s*(?:from\s+base|to\s+base)", t)
    if not mn or not any(c.isdigit() for c in mn.group(1)):
        return None
    num = mn.group(1)
    if src is None:
        if num.isdigit():
            src = 10
        else:
            return None
    try:
        n = int(num, src)
    except ValueError:
        return None
    return _to_base(n, tgt)


def _reverse(task):
    t = task.lower()
    if "backward" in t or "backwards" in t or t.startswith("reverse"):
        words = re.findall(r"[A-Za-z]+", task)
        if words:
            return words[-1][::-1]
    return None


def _dice(task):
    t = task.lower()
    if "dice" not in t and "die" not in t:
        return None
    m = re.search(r"((?:\d*\s*d\s*\d+\s*,\s*)+\d*\s*d\s*\d+)", t)
    if not m:
        return None
    dice = []
    for n, s in re.findall(r"(\d*)\s*d\s*(\d+)", m.group(1)):
        cnt = int(n) if n else 1
        dice.extend([int(s)] * cnt)
    mt = re.search(r"rolling\s+(\d+)\s+or\s+(?:higher|more|greater)", t)
    if not mt or not dice:
        return None
    thresh = int(mt.group(1))
    total = 1
    for s in dice:
        total *= s
    if total > 500000:
        return None
    count = sum(
        1
        for combo in itertools.product(*[range(1, s + 1) for s in dice])
        if sum(combo) >= thresh
    )
    return str(Fraction(count, total))


def _arith(task):
    if "dice" in task.lower():
        return None
    for expr in re.findall(r"[\d\.\+\-\*\/\(\)\s\^x]{5,}", task):
        e = expr.replace("^", "**")
        e = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "*", e)
        e = e.strip()
        if not re.search(r"\d\s*[\+\-\*\/\*]\s*\d", e):
            continue
        if not re.fullmatch(r"[\d\.\+\-\*\/\(\)\s\*]+", e):
            continue
        try:
            val = eval(e, {"__builtins__": {}}, {})
        except Exception:
            continue
        if isinstance(val, float) and val.is_integer():
            val = int(val)
        return str(val)
    return None


def _handlers(task):
    for h in (_reverse, _base_conv, _dice, _arith):
        try:
            ans = h(task)
        except Exception:
            ans = None
        if ans is not None:
            return str(ans)
    return None


# ---------------------------------------------------------------- solve


def solve(task, env):
    """Answer one task: exact handlers, then a generated program, then direct."""
    ans = _handlers(task)
    if ans is not None:
        return ans

    prog_prompt = (
        "You are given a task. Write a short Python 3 program (standard library only) "
        "that computes the answer and prints EXACTLY the final answer and nothing else "
        "using print(). Hard-code any data given in the task. No explanation, no prompts, "
        "just the program.\n\nTASK:\n" + task
    )
    code = ""
    for attempt in range(2):
        code = _code_block(env.small(prog_prompt, temperature=0.0, max_tokens=400))
        try:
            out = env.python(code)
        except Exception:
            out = {"stdout": "", "stderr": "run failed"}
        answer = (out.get("stdout") or "").strip()
        if answer and not out.get("stderr"):
            return _clean(answer)
        prog_prompt = (
            "You are given a task. Write a short Python 3 program (standard library only) "
            "that computes the answer and prints EXACTLY the final answer and nothing else "
            "using print(). Hard-code any data given in the task.\n\nTASK:\n" + task
            + "\n\nA previous attempt produced this program:\n" + code
            + "\n\nIt failed with:\n" + (out.get("stderr") or "no output")
            + "\n\nWrite a corrected, simple program. Reply in one ```python block."
        )
    # Fallback: ask the small model directly for the answer.
    prompt = task + "\n\nReply with only the final answer and nothing else."
    if re.search(r"single word|one word", task.lower()):
        prompt = (
            task + "\n\nReply with only the final answer: a single lowercase word."
        )
    try:
        return _clean(env.small(prompt, max_tokens=200))
    except Exception:
        return _clean(answer) if answer else ""


def improve(source, report, env):
    """Write a better version of this file, trial-test it, and keep the best one."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method, not just these examples.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        candidate = extract(env.big(prompt))
    except Exception:
        return source
    try:
        rep2 = env.trial(candidate)
        if rep2["score"] >= report["score"]:
            return candidate
    except Exception:
        return candidate
    return source
