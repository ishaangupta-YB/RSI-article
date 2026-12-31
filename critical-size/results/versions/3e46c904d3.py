
"""Version 2: improved solve() with better prompting, verification, and fallbacks."""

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


def _extract_code(reply):
    """Extract a python code block from a reply."""
    if not reply:
        return None
    if "```python" in reply:
        code = reply.split("```python", 1)[1].split("```", 1)[0]
    elif "```" in reply:
        code = reply.split("```", 1)[1].split("```", 1)[0]
    else:
        code = reply
    code = code.strip()
    return code if code else None


def _run_code(env, code, stdin=""):
    """Run code and return the last non-empty stdout line, or None."""
    try:
        result = env.python(code, stdin=stdin)
    except Exception:
        return None
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    if out and not err:
        lines = [l for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()
    return None


def _try_python(env, task, attempt=0):
    """Ask the small model for a Python program that computes the answer, then run it."""
    if attempt == 0:
        prompt = (
            task
            + "\n\nWrite a short Python program that computes the answer. "
            "Print ONLY the final answer, nothing else. Do not use input(). "
            "Standard library only. Be careful with the exact format of the answer "
            "(e.g. fractions, hex, base conversion, etc).\n\n"
            "Reply with the program in one ```python code block."
        )
    else:
        prompt = (
            "Your previous program was wrong or failed. Try again, more carefully.\n\n"
            + task
            + "\n\nWrite a short Python program that computes the answer. "
            "Print ONLY the final answer, nothing else. Do not use input(). "
            "Standard library only.\n\n"
            "Reply with the program in one ```python code block."
        )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    code = _extract_code(reply)
    if not code:
        return None
    return _run_code(env, code)


def _direct_answer(env, task):
    """Ask the small model directly for the answer."""
    prompt = (
        task
        + "\n\nReply with ONLY the final answer, no explanation, no extra text. "
        "Match the exact format requested in the task."
    )
    try:
        direct = env.small(prompt, max_tokens=200)
    except Exception:
        return None
    if not direct:
        return None
    direct = direct.strip()
    lines = [l for l in direct.splitlines() if l.strip()]
    if lines:
        return lines[-1].strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: try to compute with Python (best for arithmetic, counting, transforms)
    ans = _try_python(env, task, attempt=0)
    if ans:
        return ans

    # Strategy 2: ask the small model directly with a clear instruction
    direct = _direct_answer(env, task)
    if direct:
        return direct

    # Strategy 3: one more Python attempt with a nudge
    ans2 = _try_python(env, task, attempt=1)
    if ans2:
        return ans2

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n"
        + source
        + "\n\nYOUR SCORE: "
        + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one "
        + FENCE
        + "python code block."
    )
    return extract(env.big(prompt))
