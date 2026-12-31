
"""Version 1: use the small model to write Python programs, run them, and fall back to direct answers."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


def _code_from_reply(reply):
    """Pull a python code block out of a reply, or return the whole reply if none."""
    if FENCE in reply:
        parts = reply.split(FENCE)
        # blocks are at odd indices when the fence is a delimiter
        cands = []
        for i in range(1, len(parts), 2):
            block = parts[i]
            # strip language tag on first line
            nl = block.find("\n")
            if nl != -1 and block[:nl].strip().lower() in ("python", "py", "python3", ""):
                block = block[nl + 1:]
            cands.append(block)
        for b in cands:
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
        if cands:
            return cands[0]
    return reply


def _ask_program(task, env):
    """Ask the small model for a Python program that solves the task."""
    prompt = (
        "Write a short Python program that solves the task below. "
        "The program reads the task from standard input and prints ONLY the final answer to stdout. "
        "Use only the standard library. Do not include explanations outside the code block.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with a single ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    return _code_from_reply(reply)


def _run_program(code, task, env):
    """Run the generated program with the task as stdin. Return stdout or None on failure."""
    if not code or not code.strip():
        return None
    try:
        res = env.python(code, stdin=task)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    if not out:
        return None
    return out


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First try: have the small model write a program and run it.
    try:
        code = _ask_program(task, env)
        out = _run_program(code, task, env)
        if out:
            return out
    except Exception:
        pass

    # Second try: ask the model to write a program that uses only the numbers/words
    # from the task, then run it. This handles arithmetic-style tasks.
    try:
        prompt = (
            "Write a Python program that computes the answer to this task. "
            "The program should print ONLY the final answer, with no extra text. "
            "Use the standard library only.\n\n"
            "TASK:\n" + task + "\n\n"
            "Reply with a single ```python code block."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=400)
        code = _code_from_reply(reply)
        out = _run_program(code, task, env)
        if out:
            return out
    except Exception:
        pass

    # Fallback: direct answer from the small model.
    try:
        return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200).strip()
    except Exception:
        return ""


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
        + "\n\nKey advice: the small model is good at writing short Python programs but bad at mental arithmetic. "
        "A reliable general method is to ask the small model to WRITE A PYTHON PROGRAM that solves the task, "
        "run it with env.python, and return its stdout. Fall back to a direct answer only if that fails. "
        "Handle extraction of code blocks robustly (strip language tags, try multiple blocks).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
