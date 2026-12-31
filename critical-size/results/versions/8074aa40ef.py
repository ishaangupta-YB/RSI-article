
"""Version 2. Better computational detection, output normalization, retries."""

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


def _looks_computational(task):
    t = task.lower()
    if re.search(r"0x[0-9a-f]+", task):
        return True
    if re.search(r"\b(bit|binary|hex|hexadecimal|twos|two's|shift|>>|<<)\b", t):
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
    if re.search(r"\bspell\b.*\bbackward\b|\bbackward\b|\breverse\b|\bbackwards\b", t):
        return True
    if re.search(r"\bminimum number of (character )?swaps\b", t):
        return True
    if re.search(r"\bswap", t) and re.search(r"\b0\b|\b1\b", task):
        return True
    return False


def _normalize_answer(task, out):
    """Post-process the computed output to match expected format."""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return out.strip()
    ans = lines[-1]
    # If the task talks about hexadecimal and expects 0x prefix
    t = task.lower()
    if re.search(r"hexidecimal|hexadecimal", t) and re.search(r"0x", task):
        # ensure 0x prefix if it looks like a bare hex number
        if re.fullmatch(r"[0-9a-fA-F]+", ans) and not ans.lower().startswith("0x"):
            # only if the task's example uses 0x
            if "0x" in task:
                ans = "0x" + ans
    return ans


def _solve_computational(task, env):
    prompt = (
        "Write a short, correct Python program that computes the answer to the task below "
        "and prints ONLY the final answer (no extra text, no labels).\n\n"
        "TASK:\n" + task + "\n\n"
        "Rules:\n"
        "- Use only the standard library.\n"
        "- Print the exact final answer and nothing else.\n"
        "- If the answer is a fraction like a/b, print it as a/b.\n"
        "- If the task asks for a hex value like 0x..., print it exactly in that form.\n"
        "- Double-check your algorithm for correctness.\n\n"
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
        if code is None:
            cand = reply
            if FENCE in cand:
                parts = cand.split(FENCE)
                if len(parts) > 2:
                    cand = parts[1]
            if "print" in cand:
                code = cand
        if code is None:
            continue
        out = _try_python(env, code)
        if out:
            return _normalize_answer(task, out)
    return None


def _solve_reasoning(task, env):
    """Ask the small model directly, with a retry."""
    best = ""
    for attempt in range(2):
        prompt = (
            task.strip()
            + "\n\nThink step by step carefully. Then reply with ONLY the final answer "
            "on the last line, with no extra commentary after it. "
            "The last line must be just the answer itself."
        )
        try:
            reply = env.small(prompt, max_tokens=400)
        except Exception:
            reply = ""
        if not reply:
            continue
        lines = [l.strip() for l in reply.splitlines() if l.strip()]
        if lines:
            cand = lines[-1]
            # strip common prefixes like "Answer:", "The answer is"
            cand = re.sub(r"^(the answer is|answer)\s*[:\-]?\s*", "", cand, flags=re.I)
            cand = cand.strip().rstrip(".")
            if cand:
                best = cand
                # if it looks like a clean short answer, accept it
                if len(cand.split()) <= 6 and not cand.lower().startswith("the "):
                    return cand
    return best


def solve(task, env):
    if _looks_computational(task):
        ans = _solve_computational(task, env)
        if ans:
            return ans
    return _solve_reasoning(task, env)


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
