
"""Version 2: self-consistency, built-in handlers, agreement checking."""

import re
import math

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "a.py", "exec")
        except Exception: continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def builtin(task):
    """Handle obvious deterministic patterns directly."""
    t = task.strip()
    # reverse a word
    m = re.search(r"Spell this word backward.*?:\s*(\S+)", t, re.I)
    if m: return m.group(1)[::-1]
    # popcount
    m = re.search(r"How many 1 bits.*?number\s+(\d+)", t, re.I)
    if m: return str(bin(int(m.group(1))).count("1"))
    # probability exactly k heads in n flips
    m = re.search(r"probability of getting exactly\s+(\d+)\s+heads in\s+(\d+)", t, re.I)
    if m:
        k, n = int(m.group(1)), int(m.group(2))
        return str(math.comb(n, k) / 2 ** n)
    return None


def run_code(code, env):
    try:
        r = env.python(code, stdin="")
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    for line in out.splitlines():
        line = line.strip()
        if line: return line
    return None


def code_answer(task, env):
    prompt = (
        "Write a short Python 3 script that prints the answer to this problem.\n"
        "Print ONLY the answer, nothing else. Use only the standard library.\n"
        "If unsure, print nothing.\n\nTASK:\n" + task +
        "\n\nReply with only the code in a python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    parts = reply.split(FENCE + "python")
    code = parts[1].split(FENCE, 1)[0] if len(parts) > 1 else None
    if code is None:
        p2 = reply.split(FENCE)
        if len(p2) > 2: code = p2[1]
    if not code or not code.strip(): return None
    return run_code(code, env)


def direct_answer(task, env, extra=""):
    prompt = task + extra + "\n\nReply with only the final answer, no explanation."
    try:
        return env.small(prompt, max_tokens=350).strip()
    except Exception:
        return None


def solve(task, env):
    # 1. built-in fast path
    b = builtin(task)
    if b is not None: return b

    # 2. code path
    ca = None
    try: ca = code_answer(task, env)
    except Exception: ca = None

    # 3. direct path (with reasoning hint)
    da = None
    try:
        da = direct_answer(task, env,
            "\nThink step by step first, then give ONLY the final answer on the last line.")
    except Exception:
        da = None

    # Prefer agreement
    if ca and da:
        # normalize
        if ca.strip() == da.strip() or da.strip().endswith(ca.strip()):
            return ca.strip()
        # if direct ends with the code answer as last line, use it
        last = da.strip().splitlines()[-1].strip()
        if last == ca.strip(): return ca
        # disagreement: prefer code for numeric-looking, else direct
        if re.fullmatch(r"-?\d+(\.\d+)?", ca.strip() or ""):
            return ca.strip()
        return last or ca

    if ca: return ca.strip()
    if da:
        return da.strip().splitlines()[-1].strip()
    return ""


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r.get("got")) +
        ("\nERROR: " + str(r["error"]) if r.get("error") else "")
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on unseen kinds of tasks, so improve the general method.\n"
        "You may also change improve(). Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
