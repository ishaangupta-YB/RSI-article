
"""Version 1: a self-improving agent that writes and runs Python programs to solve tasks."""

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


def _run(code, stdin="", env=None):
    """Run code, return stdout (stripped) or None on failure."""
    try:
        r = env.python(code, stdin=stdin)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err and not out:
        return None
    return out


def solve(task, env):
    """Answer one task. Write a small Python program, run it, and return its output."""
    # Call 1: ask the small model to write a Python program that computes the answer.
    prompt = (
        "Write a short Python 3 program that computes the answer to the task below and prints ONLY the final answer "
        "(no units, no extra words, no quotes) to stdout.\n"
        "Use only the standard library. Do not use input(). Hard-code the data from the task in the program.\n"
        "Be careful with counting letters, arithmetic, and reversing/spelling.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with ONLY a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = None
    if FENCE + "python" in reply:
        try:
            code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
        except Exception:
            code = None
    if code:
        out = _run(code, env=env)
        if out:
            return out

    # Call 2: if the program failed, ask for a corrected program given the error / prior attempt.
    prompt2 = (
        "The previous attempt failed or produced no output. Write a simpler Python 3 program that prints ONLY the final answer.\n"
        "Previous reply:\n" + reply[:1500] + "\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with ONLY a ```python code block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = None
    if FENCE + "python" in reply2:
        try:
            code2 = reply2.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
        except Exception:
            code2 = None
    if code2:
        out = _run(code2, env=env)
        if out:
            return out

    # Call 3: fall back to asking for the answer directly, then clean it up in Python.
    reply3 = env.small(task + "\n\nReply with only the final answer, no units, no extra words.", temperature=0.0, max_tokens=200)
    ans = (reply3 or "").strip()
    # Clean up common wrappers.
    for a, b in (('"', '"'), ("'", "'"), ("`", "`")):
        if len(ans) >= 2 and ans[0] == a and ans[-1] == b:
            ans = ans[1:-1].strip()
    if ans.lower().startswith("answer:"):
        ans = ans.split(":", 1)[1].strip()
    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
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
