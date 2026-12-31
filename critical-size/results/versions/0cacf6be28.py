
"""Version 1: uses the small model to write a short Python program, runs it, and falls back to the model's direct answer."""

FENCE = "`" * 3


def extract_code(reply):
    """Pull the first python code block out of a reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body.strip()
    return None


def extract_file(reply):
    """Find the whole agent file in a reply. Try the widest block first, then each block alone."""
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


def run_program(code, env):
    """Run a snippet and return stdout, or None on failure."""
    try:
        res = env.python(code)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    return out


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. Ask the small model for a self-contained program that prints the answer.
    prog_prompt = (
        "Write a short Python 3 program (standard library only) that computes the answer to this task "
        "and prints ONLY the final answer, with no extra text.\n\n"
        "Task: " + task + "\n\n"
        "Reply with only a ```python code block."
    )
    try:
        reply = env.small(prog_prompt, temperature=0.0, max_tokens=350)
    except Exception:
        reply = ""
    code = extract_code(reply)
    if code:
        out = run_program(code, env)
        if out:
            # Take the last non-empty line as the answer.
            lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
            if lines:
                return lines[-1]

    # 2. Fallback: ask the small model directly, with a nudge to be concise.
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, no explanation.",
            temperature=0.0,
            max_tokens=350,
        )
    except Exception:
        direct = ""
    direct = (direct or "").strip()
    lines = [ln.strip() for ln in direct.splitlines() if ln.strip()]
    return lines[-1] if lines else direct


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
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
    return extract_file(env.big(prompt))
