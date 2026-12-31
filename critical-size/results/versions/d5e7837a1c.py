
"""Version 1: write Python programs with the small model, run them with env.python, and fall back to direct answers."""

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


def extract_code(reply):
    """Extract a Python code block (or the whole reply) from a small-model reply."""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b.startswith("python"): b = b[6:]
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def run_program(code, stdin=""):
    """Run code with env.python; return stdout or None on failure."""
    try:
        r = env_global.python(code, stdin)
    except Exception:
        return None
    if r.get("stderr"):
        return None
    return r.get("stdout", "")


env_global = None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global env_global
    env_global = env

    # Attempt 1: ask the small model for a short Python program that computes the answer.
    prog_prompt = (
        "Write a short Python 3 program (standard library only) that computes the answer to the task below and prints it.\n"
        "Print only the final answer, with no extra words. Read no input; hardcode the task's data.\n"
        "Reply with only a ```python code block.\n\n"
        "TASK:\n" + task
    )
    reply = env.small(prog_prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    if code:
        out = run_program(code)
        if out is not None:
            out = out.strip()
            if out and len(out) < 500:
                return out

    # Attempt 2: ask the small model to reason step by step and give the final answer.
    ans_prompt = (
        "Solve the task below carefully. Think step by step, then give the final answer on its own last line.\n"
        "Reply with only the final answer.\n\n"
        "TASK:\n" + task
    )
    reply = env.small(ans_prompt, temperature=0.0, max_tokens=350)
    lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
    if lines:
        return lines[-1]

    # Attempt 3: another program attempt with a different framing.
    prog_prompt2 = (
        "Write a Python 3 program that solves the task below exactly and prints the final answer.\n"
        "Be careful with edge cases (parity, negative numbers, fractions reduced to lowest terms, bases > 10 using lowercase letters).\n"
        "Reply with only a ```python code block.\n\n"
        "TASK:\n" + task
    )
    reply = env.small(prog_prompt2, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    if code:
        out = run_program(code)
        if out is not None and out.strip():
            return out.strip()

    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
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
