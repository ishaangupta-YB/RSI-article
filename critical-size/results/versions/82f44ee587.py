
"""Version 1: solve() tries to have the small model write a Python program
that computes the answer, runs it with env.python, and falls back to asking
the small model directly."""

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


def _clean(text):
    """Trim a raw answer to a short final-answer string."""
    text = text.strip()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines: return ""
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: have the small model write a program that computes the answer.
    code_prompt = (
        "Write a self-contained Python 3 program (standard library only) that "
        "computes the answer to the task below and prints ONLY the final answer "
        "(no explanation, no labels, no extra text) with print().\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in one ```python code block."
    )
    reply = env.small(code_prompt, max_tokens=400)
    parts = reply.split(FENCE + "python")[1:]
    blocks = []
    for p in parts:
        b = p.split(FENCE, 1)[0]
        if b.strip(): blocks.append(b)
    if not blocks and reply.strip():
        blocks = [reply]
    for b in blocks:
        try:
            out = env.python(b)
        except Exception:
            continue
        stdout = (out.get("stdout") or "").strip()
        err = (out.get("stderr") or "").strip()
        if stdout:
            return _clean(stdout)
        if not err:
            continue
    # Attempt 2: ask the small model directly for the answer.
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        max_tokens=400,
    )
    return _clean(direct)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The small model is weak at arithmetic and spelling but decent at writing short Python programs, so solve() should usually have it write a program that computes the answer, run that with env.python, and only fall back to answering directly.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
