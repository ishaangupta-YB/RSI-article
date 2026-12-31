
"""Version 1: detect computational tasks and solve them with env.python()."""

FENCE = "`" * "python"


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


def _try_python_solve(task, env):
    """Try to solve a computational task with env.python. Return answer string or None."""
    # Heuristics: task looks computational if it has numbers/expressions/hex/bits
    import re
    computish = bool(re.search(
        r"(0x[0-9a-fA-F]+|\b\d+\b|<<|>>|\*|\+|/|//|%|\bcount\b|\bbit\b|\bprobability\b|"
        r"binary|hex|decimal|sum|product|factorial|gcd|lcm|modulo|remainder|fibonacci|"
        r"prime|swap|alternating|representation)",
        task,
    ))
    if not computish:
        return None

    # Strategy: ask small model to write a short Python snippet that prints the answer
    prompt = (
        "Write a short Python 3 program (standard library only) that prints the final answer "
        "to this task. Print ONLY the answer, nothing else.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only the Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None

    # Extract code
    code = None
    if "```python" in reply:
        code = reply.split("```python", 1)[1].split("```", 1)[0]
    elif "```" in reply:
        code = reply.split("```", 1)[1].split("```", 1)[0]
    else:
        code = reply
    code = code.strip()
    if not code:
        return None

    # Run it
    try:
        res = env.python(code)
        out = (res.get("stdout") or "").strip()
        err = (res.get("stderr") or "").strip()
        if out:
            # Take last non-empty line as the answer
            lines = [l for l in out.splitlines() if l.strip()]
            return lines[-1].strip()
        # If error, fall through
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, try programmatic solution
    ans = _try_python_solve(task, env)
    if ans is not None:
        return ans
    # Fall back to small model
    return env.small(task + "\n\nReply with only the final answer.")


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
