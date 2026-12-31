
"""Version 2. Better answer extraction, more computational patterns, format awareness."""

import re
import math
import json

FENCE = "`" * 3


def extract(reply):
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


def _try_python(env, code, stdin=""):
    try:
        res = env.python(code, stdin)
        out = (res.get("stdout") or "").strip()
        err = (res.get("stderr") or "").strip()
        if out == "" and err:
            return None
        return out
    except Exception:
        return None


def _clean_answer(text):
    """Extract the most likely final answer token from a line/sentence."""
    if not text:
        return ""
    t = text.strip()
    # If it's already short, keep it
    if len(t) <= 40 and "\n" not in t:
        # But strip trailing punctuation/colons
        t2 = t.rstrip(":;,.")
        # Look for a trailing number/hex token
        m = re.search(r"(-?0x[0-9a-fA-F]+|-?\d+/\d+|-?\d+)$", t2)
        if m and m.group(1) != t2:
            return m.group(1)
        if t2:
            return t2
    # Try to find last number/hex/fraction token
    m = re.search(r"(-?0x[0-9a-fA-F]+|-?\d+/\d+|-?\d+)", t)
    if m:
        return m.group(1)
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if lines:
        last = lines[-1].rstrip(":;,.")
        m = re.search(r"(-?0x[0-9a-fA-F]+|-?\d+/\d+|-?\d+)$", last)
        if m:
            return m.group(1)
        return last
    return t


def _looks_computational(task):
    t = task.lower()
    if re.search(r"0x[0-9a-f]+", task) or re.search(r"\b(bit|binary|hex|hexadecimal|twos|two's|shift|>>|<<)\b", t):
        return True
    if re.search(r"\bhow many\b", t) or re.search(r"\bcount\b", t):
        return True
    if re.search(r"\b(sum|product|difference|average|mean|median|total|factor|prime|gcd|lcm|modulus|remainder|divisible)\b", t):
        return True
    if re.search(r"\bdice\b|\bodds\b|\bprobability\b|\bd[0-9]+\b", t):
        return True
    if re.search(r"\(\s*[-+*/().\s0-9a-fA-Fx]+\s*\)\s*$", task.strip()):
        return True
    if re.search(r"\blegs\b", t) and re.search(r"\d", task):
        return True
    if re.search(r"spell .* backward|backward.*example", t):
        return True
    if re.search(r"\breverse\b|\bpalindrome\b", t):
        return True
    # Alternating / swap / algorithmic
    if re.search(r"minimum number of .* swaps|alternating", t):
        return True
    return False


def _solve_computational(task, env):
    prompt = (
        "Write a short Python program that computes the answer to the task below "
        "and prints ONLY the final answer (no extra text).\n\n"
        "TASK:\n" + task + "\n\n"
        "Rules:\n"
        "- Use only the standard library.\n"
        "- Print the exact final answer and nothing else on the last line.\n"
        "- If the task specifies an output format (e.g. '0x...' hex, negative as '-0x3', fraction a/b), follow it exactly.\n"
        "- If the answer is a fraction like a/b, print it as a/b.\n\n"
        "Reply with the program in a ```python code block."
    )
    for _ in range(3):
        try:
            reply = env.small(prompt, max_tokens=400)
        except Exception:
            break
        code = None
        if FENCE + "python" in reply:
            try:
                code = extract(reply)
            except Exception:
                code = None
        if code is None and "print" in reply:
            cand = reply
            if FENCE in cand:
                parts = cand.split(FENCE)
                if len(parts) > 2:
                    cand = parts[1]
            code = cand
        if code is None:
            continue
        out = _try_python(env, code)
        if out:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            if lines:
                return lines[-1]
    return None


def _direct_solve(task, env):
    """Ask small model directly, extract clean final answer."""
    # Check for format instructions
    fmt = ""
    m = re.search(r"[Rr]eply (?:only )?with the final ([a-z]+)", task)
    if m:
        fmt = m.group(1)
    prompt = (
        task.strip()
        + "\n\nThink step by step, then reply with ONLY the final answer "
        "on the last line, with no extra commentary after it."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        reply = ""
    if not reply:
        return ""
    return _clean_answer(reply)


def solve(task, env):
    # 1) Computational path
    if _looks_computational(task):
        ans = _solve_computational(task, env)
        if ans:
            ans = ans.strip()
            # Format fix: if task wants 0x... and we got bare hex
            if re.search(r"0x[0-9a-fA-F]+", task) and re.fullmatch(r"[0-9a-fA-F]+", ans):
                # check task expects 0x prefix
                if "0x" in task and re.search(r"hexidecimal|hexadecimal|0x", task, re.I):
                    ans = "0x" + ans
            return ans

    # 2) Direct model fallback
    return _direct_solve(task, env)


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
