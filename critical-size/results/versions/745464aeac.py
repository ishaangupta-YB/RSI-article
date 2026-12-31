
"""Version 2: improved solve with better prompting, format awareness, and verification."""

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


def _try_python(env, task):
    """Ask the small model for a Python program, run it, return last non-empty stdout line."""
    prompt = (
        task
        + "\n\nWrite a short Python program that computes the answer to the task above. "
        "Print ONLY the final answer, nothing else. Do not use input(). "
        "Standard library only. Be careful with the exact output format the task requests "
        "(e.g., hex, fraction, decimal).\n\n"
        "Reply with the program in one ```python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    code = _extract_code(reply)
    if not code:
        return None
    try:
        result = env.python(code, stdin="")
    except Exception:
        return None
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    if out and not err:
        lines = [l for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()
    return None


def _direct_answer(env, task):
    """Ask the small model directly for just the answer."""
    prompt = (
        task
        + "\n\nReply with ONLY the final answer, no explanation, no restating the question. "
        "Just the answer itself."
    )
    try:
        reply = env.small(prompt, max_tokens=200)
    except Exception:
        return None
    if not reply:
        return None
    reply = reply.strip()
    lines = [l for l in reply.splitlines() if l.strip()]
    if not lines:
        return None
    ans = lines[-1].strip()
    # Strip common prefixes like "Answer:", "The answer is", etc.
    for prefix in ("Answer:", "answer:", "The answer is", "the answer is", "Answer is", "answer is"):
        if ans.startswith(prefix):
            ans = ans[len(prefix):].strip()
    return ans if ans else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: compute with Python (best for arithmetic, counting, transforms)
    ans1 = _try_python(env, task)
    # Strategy 2: ask the small model directly
    ans2 = _direct_answer(env, task)

    # Prefer Python result if we have one, since it's computed.
    # But if the direct answer looks like a clean short answer and python failed, use it.
    if ans1:
        return ans1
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
