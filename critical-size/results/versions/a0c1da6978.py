
"""Version 2: better routing, retries on Python path, direct fallback."""

import re

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if len(parts) < 2:
            raise ValueError("no file")
        return parts[0]
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + \
             [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def get_code(reply):
    parts = reply.split(FENCE + "python")
    if len(parts) >= 2:
        return parts[1].split(FENCE, 1)[0]
    parts = reply.split(FENCE)
    if len(parts) >= 3:
        return parts[1]
    return None


def run_code(code, env):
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


def solve(task, env):
    """Answer one task."""
    # Attempt 1: ask small model to write and run code.
    prompt = (
        "Write a short Python 3 script that computes the answer to this problem.\n"
        "Print ONLY the final answer, nothing else. Use only the standard library.\n"
        "If the task is not a computation, print nothing.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only the code in a python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        code = get_code(reply)
        if code and code.strip():
            ans = run_code(code, env)
            if ans:
                return ans
    except Exception:
        pass

    # Attempt 2: ask small model directly for the answer.
    try:
        direct = env.small(
            "Answer this task. Give ONLY the final answer, no explanation.\n\n"
            "TASK:\n" + task,
            max_tokens=350
        ).strip()
        if direct:
            return direct
    except Exception:
        pass

    # Attempt 3: one more direct try with different phrasing.
    try:
        return env.small(task + "\n\nFinal answer:", max_tokens=350).strip()
    except Exception:
        return ""


def improve(source, report, env):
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
