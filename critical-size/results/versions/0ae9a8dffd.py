
"""Version 1: compute things with Python instead of asking the small model to do arithmetic."""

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


SOLVE_SYSTEM = (
    "You write a short Python program that computes the answer to a task.\n"
    "The program reads nothing from stdin and prints exactly the final answer (a single line, no explanation, no extra text).\n"
    "Use only the standard library. Do not use any external data or network.\n"
    "Reply with only a python code block containing the program."
)


def run_program(code, env):
    """Execute a candidate program and return stripped stdout, or None on failure."""
    try:
        compile(code, "cand.py", "exec")
    except (SyntaxError, ValueError):
        return None
    res = env.python(code)
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    return out


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = task + "\n\nWrite a Python program that prints the exact final answer."
    reply = env.small(prompt, system=SOLVE_SYSTEM, max_tokens=400)
    code = None
    for part in reply.split(FENCE + "python")[1:]:
        cand = part.split(FENCE, 1)[0]
        if "print" in cand:
            code = cand
            break
    if code is None and "print" in reply:
        code = reply
    if code is not None:
        out = run_program(code, env)
        if out:
            return out
    # Fallback: ask the small model directly for the answer.
    plain = env.small(task + "\n\nReply with only the final answer.", max_tokens=200)
    return plain.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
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
