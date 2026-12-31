
"""Version 1: solve() uses the small model to write Python programs, then runs them with env.python."""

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


def extract_code(reply):
    """Extract a Python code block from a reply, or return None."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE, 1)[0]
            try:
                compile(code, "prog.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    if FENCE in reply:
        parts = reply.split(FENCE)[1:]
        for p in parts:
            try:
                compile(p, "prog.py", "exec")
                return p
            except (SyntaxError, ValueError):
                continue
    return None


PROMPT = """Write a short Python 3 program that solves the task below. The program must read from stdin if input is needed, and print ONLY the final answer (no explanation, no extra text).

Task: {task}

Rules:
- Use only the Python standard library.
- Do the computation in code, not by guessing. For counting characters or bits, use string methods, bin(), etc.
- For probability, use math.comb and exact fractions (e.g. Fraction) or float division.
- Print the answer in the simplest form the task expects (an integer, a decimal, etc.).
- Reply with only a ```python code block."""


def solve(task, env):
    """Answer one task by having the small model write code, then running it."""
    prompt = PROMPT.format(task=task)
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    if code:
        res = env.python(code)
        out = (res.get("stdout") or "").strip()
        if out:
            # Take the last non-empty line as the answer.
            lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
            if lines:
                return lines[-1]
    # Fallback: ask the model directly for the answer.
    reply2 = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200)
    return reply2.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
