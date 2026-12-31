
"""Version 1: a self-improving solver with deterministic tooling plus an LLM fallback."""

import re
from fractions import Fraction

FENCE = "`" * 3


# ---------------- deterministic helpers ----------------

def _try_caesar(task):
    if "caesar" not in task.lower():
        return None
    # longest run of uppercase words is the ciphertext
    runs = re.findall(r"[A-Z][A-Z\s']+", task)
    if not runs:
        return None
    cipher = max(runs, key=len).strip()
    words = ["THE", "AND", "OF", "TO", "IN", "IS", "IT", "ARE", "WAS", "FOR",
             "THAT", "THIS", "WITH", "NOT", "BE", "ON", "AS", "AT", "HAVE",
             "STATE", "MOST", "FROM", "WHICH", "ALL", "ONE"]
    best, best_score = None, -1
    for s in range(26):
        dec = "".join(chr((ord(c) - 65 - s) % 26 + 65) if c.isalpha() else c for c in cipher)
        w = dec.split()
        score = sum(3 for x in w if x in words) + 0.01 * len(w)
        if score > best_score:
            best, best_score = dec, score
    return best


def _try_dice(task):
    t = task.lower()
    if "d " not in t and "d" not in re.findall(r"\d+d\d+", t):
        return None
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", t)
    m = re.search(r"rolling\s+(\d+)\s+or\s+(?:higher|more|greater)", t)
    if not dice or not m:
        return None
    threshold = int(m.group(1))
    dist = {0: 1}
    for n, sides in dice:
        n, sides = int(n), int(sides)
        for _ in range(n):
            nd = {}
            for s, c in dist.items():
                for f in range(1, sides + 1):
                    nd[s + f] = nd.get(s + f, 0) + c
            dist = nd
    total = sum(dist.values())
    hit = sum(c for s, c in dist.items() if s >= threshold)
    return str(Fraction(hit, total))


def _try_hex(task):
    if "0x" not in task.lower():
        return None
    m = re.search(r"\(\(.*\)\)", task, re.S)
    expr = m.group(0) if m else None
    if expr:
        expr = expr.strip("()")
        if not re.fullmatch(r"[0-9a-fA-Fx+\-*() ]+", expr):
            expr = None
    if not expr:
        cands = re.findall(r"[0-9a-fA-Fx+\-*() ]+", task)
        cands = [c for c in cands if "0x" in c.lower()]
        if not cands:
            return None
        expr = max(cands, key=len).strip()
    try:
        val = eval(expr, {"__builtins__": {}}, {})
        if not isinstance(val, int):
            return None
        return hex(val) if val >= 0 else "-0x%x" % -val
    except Exception:
        return None


# ---------------- llm helpers ----------------

def _run_program(task, env):
    prompt = (
        "Write a short Python 3 program (standard library only) that computes the "
        "final answer to the task below and prints it. The program must read no "
        "input. Print ONLY the final answer, nothing else, as the last line of "
        "output. Do mental work in code, not in your head.\n\nTASK: " + task
    )
    code = env.small(prompt, temperature=0.0, max_tokens=400)
    if "```" in code:
        parts = code.split("```")
        code = parts[1] if len(parts) > 1 else code
        if code.startswith("python"):
            code = code[6:]
    if not code.strip():
        return None
    try:
        res = env.python(code)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if not out and res.get("stderr"):
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else None


def _direct(task, env):
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=400).strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for fn in (_try_caesar, _try_dice, _try_hex):
        try:
            r = fn(task)
        except Exception:
            r = None
        if r:
            return str(r)
    ans = _run_program(task, env)
    if ans:
        return ans
    return _direct(task, env)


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
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
    return reply
