
"""Version 2: better prompts, multi-path answering, self-verification."""

import re
import itertools

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no block")
        blocks = [parts[0].split(FENCE, 1)[0]] if len(parts) > 1 else [parts[0]]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]]
        blocks += [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _get_code(reply):
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    if FENCE in reply:
        parts = reply.split(FENCE)
        if len(parts) >= 3:
            return parts[1]
    return None


def try_python(task, env):
    prompt = (
        "Write a Python 3 script to solve this task. Print ONLY the final answer, "
        "nothing else. Use only the standard library. Be careful with the logic.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the code in a python code block."
    )
    try:
        reply = env.small(prompt, temperature=0.2, max_tokens=400)
    except Exception:
        return None
    code = _get_code(reply)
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


def direct_answer(task, env):
    prompt = (
        task +
        "\n\nThink step by step, then give ONLY the final answer on the last line."
    )
    reply = env.small(prompt, temperature=0.3, max_tokens=400)
    lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def solve(task, env):
    candidates = []
    # Path 1: Python execution
    try:
        a = try_python(task, env)
        if a:
            candidates.append(a)
    except Exception:
        pass
    # Path 2: direct answer
    try:
        b = direct_answer(task, env)
        if b:
            candidates.append(b)
    except Exception:
        pass
    # If both agree, return. Otherwise prefer the direct answer (more general).
    if len(candidates) >= 2 and candidates[0] == candidates[1]:
        return candidates[0]
    if candidates:
        # prefer last (direct) if we have both and they disagree
        return candidates[-1]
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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
