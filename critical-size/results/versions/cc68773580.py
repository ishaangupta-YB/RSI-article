
"""Version 2: Python-first approach with better prompting and output extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code(reply):
    """Extract python code from a reply."""
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif FENCE in reply:
        code = reply.split(FENCE, 1)[1].split(FENCE, 1)[0]
    else:
        code = reply
    return code.strip()


def _try_python(task, env):
    """Ask the small model for a Python program, run it, return the result."""
    prompt = (
        "Write a complete Python program that solves this task and prints the answer.\n"
        "The program must print ONLY the final answer - no extra text, no labels, no explanations.\n"
        "Use only the standard library.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with one " + FENCE + "python code block containing the complete program."
    )
    try:
        reply = env.small(prompt, max_tokens=350)
    except Exception:
        return None

    code = _extract_code(reply)
    if not code or "def solve" in code:
        return None

    try:
        res = env.python(code, "")
    except Exception:
        return None

    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()

    # If there's an error and no output, fail
    if err and not out:
        return None

    # Take the last non-empty line as the answer
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return None


def _direct_answer(task, env):
    """Ask the small model directly for the final answer."""
    prompt = (
        task + "\n\n"
        "Think step by step, then reply with ONLY the final answer on the last line. "
        "No explanation in the final answer."
    )
    try:
        reply = (env.small(prompt, max_tokens=350) or "").strip()
    except Exception:
        return ""
    # Take the last non-empty line
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Try Python first - it's deterministic and correct
    ans = _try_python(task, env)
    if ans:
        return ans

    # Strategy 2: Direct answer from small model
    ans = _direct_answer(task, env)
    if ans:
        return ans

    # Strategy 3: Try Python again with a different prompt
    prompt = (
        "Write a Python program to solve:\n" + task + "\n"
        "Print the answer only."
    )
    try:
        reply = env.small(prompt, max_tokens=350)
        code = _extract_code(reply)
        if code and "def solve" not in code:
            res = env.python(code, "")
            out = (res.get("stdout") or "").strip()
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            if lines:
                return lines[-1]
    except Exception:
        pass

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] +
        "\nEXPECTED: " + r["expected"] +
        "\nGOT: " + str(r["got"]) +
        (("\nERROR: " + str(r.get("error", ""))) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on unseen task types, so improve the general method.\n"
        "Keep both solve() and improve() functions with their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
