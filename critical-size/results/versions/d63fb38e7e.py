
"""Version 1: improved solve() with task routing, python verification, and better prompting."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def _try_python(task, env, max_tokens=350):
    """Ask the small model for a Python program that computes the answer, run it, and return the result."""
    prompt = (
        "Write a short, complete Python program that prints the answer to this task.\n"
        "Only use the standard library. Print ONLY the final answer, nothing else.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with a single " + FENCE + "python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=max_tokens)
    except Exception:
        return None
    # extract code
    code = None
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif FENCE in reply:
        code = reply.split(FENCE, 1)[1].split(FENCE, 1)[0]
    else:
        code = reply
    if not code or "def solve" in code:
        return None
    try:
        res = env.python(code, "")
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if out and not err:
        return out
    if out:
        return out
    return None


def _direct_answer(task, env):
    """Ask the small model directly for the final answer."""
    prompt = task + "\n\nReply with only the final answer, no explanation."
    try:
        return (env.small(prompt, max_tokens=350) or "").strip()
    except Exception:
        return ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.lower()
    # Route: try python for computation-heavy tasks
    python_keywords = [
        "swap", "minimum number", "odds", "probability", "fraction",
        "count", "how many times", "appear", "sum of", "calculate",
        "compute", "dice", "1d", "encrypt", "decrypt", "caesar",
        "binary", "alternating", "gcd", "lcm", "prime", "factor",
        "modulo", "remainder", "product", "average", "median",
        "convert", "binary string", "hex", "base"
    ]
    use_python = any(k in t for k in python_keywords)

    if use_python:
        ans = _try_python(task, env)
        if ans:
            return ans

    # Fall back to direct answer
    ans = _direct_answer(task, env)
    if ans:
        return ans

    # Last resort: python attempt
    ans = _try_python(task, env)
    if ans:
        return ans
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) +
        (("\nERROR: " + str(r.get("error", ""))) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
