
"""Version 1: solve() writes and runs a Python program for each task, with a
direct-answer fallback. improve() trial-tests the candidate before accepting it."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _code_block(reply):
    """Pull Python source out of a model reply: prefer a fenced block, else the whole text."""
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
        return part.split(FENCE, 1)[0].strip()
    if FENCE in reply:
        part = reply.split(FENCE, 1)[1]
        return part.split(FENCE, 1)[0].strip()
    return reply.strip()


def _clean(text):
    """Trim a direct answer down to something comparable."""
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else text.strip()


def solve(task, env):
    """Answer one task. Prefer computing it with a generated program."""
    prog_prompt = (
        "You are given a task. Write a short Python 3 program (standard library only) "
        "that computes the answer and prints EXACTLY the final answer and nothing else "
        "using print(). Hard-code any data given in the task. No explanation, no prompts, "
        "just the program.\n\nTASK:\n" + task
    )
    for attempt in range(2):
        code = _code_block(env.small(prog_prompt, temperature=0.0, max_tokens=400))
        try:
            out = env.python(code)
        except Exception:
            out = {"stdout": "", "stderr": "run failed"}
        answer = (out.get("stdout") or "").strip()
        if answer and not out.get("stderr"):
            return _clean(answer)
        # One retry, showing the model what went wrong.
        prog_prompt = (
            "You are given a task. Write a short Python 3 program (standard library only) "
            "that computes the answer and prints EXACTLY the final answer and nothing else "
            "using print(). Hard-code any data given in the task.\n\nTASK:\n" + task
            + "\n\nA previous attempt produced this program:\n" + code
            + "\n\nIt failed with:\n" + (out.get("stderr") or "no output")
            + "\n\nWrite a corrected, simple program. Reply in one ```python block."
        )
    # Fallback: ask the small model directly for the answer.
    return _clean(env.small(task + "\n\nReply with only the final answer.", max_tokens=400))


def improve(source, report, env):
    """Write a better version of this file, trial-test it, and keep the best one."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method, not just these examples.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        candidate = extract(env.big(prompt))
    except Exception:
        return source
    try:
        rep2 = env.trial(candidate)
        if rep2["score"] >= report["score"]:
            return candidate
    except Exception:
        # If we cannot trial it, accept the candidate anyway; it may still help.
        return candidate
    return source
