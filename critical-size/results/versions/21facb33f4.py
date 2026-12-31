 code block.
"""


def run_program(code, task, env):
    """Run a candidate program with TASK defined; return stripped stdout or None."""
    wrapped = "TASK = " + repr(task) + "\n" + code
    try:
        res = env.python(wrapped)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    return out if out else None


def _ask_program(task, env, extra=""):
    """Ask the small model for a program, extract it, run it. Return output or None."""
    prompt = SOLVER_SYSTEM + extra + "\n\nTASK:\n" + task
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    if FENCE not in reply:
        return None
    try:
        code = extract(reply)
    except Exception:
        return None
    if not code:
        return None
    return run_program(code, task, env)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: program from the small model.
    out = _ask_program(task, env)
    if out is not None:
        return out
    # Attempt 2: ask for a simpler program.
    out = _ask_program(
        task,
        env,
        extra="\nWrite the simplest possible Python 3 program. Print only the answer.",
    )
    if out is not None:
        return out
    # Attempt 3: direct answer from the small model.
    return env.small(
        task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200
    ).strip()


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
