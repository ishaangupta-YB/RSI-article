
"""Version 2: robust Python path with retry, better direct prompts, multi-strategy."""

import re
import json

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file")
        return parts[0].split(FENCE, 1)[0]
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


def get_code(reply):
    """Extract a python code block from a reply."""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    parts = reply.split(FENCE)
    if len(parts) >= 3:
        return parts[1]
    return None


def try_python(task, env, prompt_style=0):
    """Try to answer by writing a small Python program. Return None if unsure."""
    if prompt_style == 0:
        prompt = (
            "Write a short Python 3 script that computes and prints the answer to this problem.\n"
            "Print ONLY the final answer, nothing else. Use only the standard library.\n"
            "Be careful with the logic. If you cannot solve it with code, print nothing.\n\n"
            "TASK:\n" + task + "\n\n"
            "Reply with only the code in a python code block."
        )
    else:
        prompt = (
            "Problem:\n" + task + "\n\n"
            "Write Python code to solve it. Print only the answer.\n"
            "```python\n"
        )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    code = get_code(reply)
    if not code or not code.strip():
        return None
    try:
        r = env.python(code, stdin="")
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if not out:
        return None
    for line in out.splitlines():
        line = line.strip()
        if line:
            return line
    return None


def direct_answer(task, env, style=0):
    """Ask the small model directly for the final answer."""
    if style == 0:
        prompt = task + "\n\nThink briefly, then reply with ONLY the final answer on the last line."
    elif style == 1:
        prompt = (
            "Solve this step by step, then give the final answer.\n\n" + task +
            "\n\nFinal answer:"
        )
    else:
        prompt = task + "\n\nAnswer:"
    try:
        reply = env.small(prompt, max_tokens=350)
    except Exception:
        return None
    if not reply:
        return None
    # take last non-empty line as the answer
    lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []

    # Try python path with two prompt styles (2 calls max, save 1 for direct)
    try:
        a = try_python(task, env, 0)
        if a:
            candidates.append(a)
    except Exception:
        pass

    # If python gave something, trust it for computational tasks; otherwise try direct
    if not candidates:
        try:
            a = direct_answer(task, env, 1)
            if a:
                candidates.append(a)
        except Exception:
            pass

    if candidates:
        return candidates[0]

    # last resort
    try:
        a = direct_answer(task, env, 0)
        if a:
            return a
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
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
