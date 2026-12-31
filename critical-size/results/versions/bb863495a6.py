
"""Version 2: Better prompting, verification via python, and self-checks."""

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def run_code_get_answer(code, env):
    try:
        res = env.python(code)
        out = res.get("stdout", "")
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1]
    except Exception:
        pass
    return None


def try_python(task, env):
    """Ask small model to write a program, run it, return last stdout line."""
    prompt = (
        "Write a complete Python program that reads nothing, computes the answer "
        "to this task, and prints ONLY the final answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with just the Python code inside a ```python block. "
        "Print only the answer, no extra text."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0]
            return run_code_get_answer(code, env)
    except Exception:
        pass
    return None


def direct_answer(task, env):
    prompt = (
        task + "\n\n"
        "Show brief reasoning, then on the very last line write exactly:\n"
        "ANSWER: <the answer>\n"
        "The answer must be just the raw value, no extra words."
    )
    reply = env.small(prompt, max_tokens=350)
    for line in reversed(reply.splitlines()):
        line = line.strip()
        if line.upper().startswith("ANSWER:"):
            return line.split(":", 1)[1].strip()
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def solve(task, env):
    # Strategy 1: Python-based (good for computation, base conversion, etc.)
    a = try_python(task, env)
    if a and 0 < len(a) < 300:
        return a

    # Strategy 2: direct
    b = direct_answer(task, env)
    if b:
        return b
    return ""


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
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
