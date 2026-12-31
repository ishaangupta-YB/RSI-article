
"""Version 1: compute answers with Python when possible."""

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


def _try_exec_answer(code, env):
    """Run code that sets `answer`. Return str(answer) or None."""
    wrapper = code + "\nprint(answer)\n"
    res = env.python(wrapper)
    if res["stderr"]:
        return None
    out = res["stdout"].strip()
    return out if out else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: get the model to write a Python snippet that computes the answer.
    prompt = (
        task.strip()
        + "\n\nWrite a short Python snippet that computes the answer. "
        "Assign the final answer to a variable named `answer`. "
        "Do not print anything. Reply with only the Python code, no explanation."
    )
    code = env.small(prompt, max_tokens=400)
    # Strip any accidental fences or prose.
    if FENCE in code:
        code = code.split(FENCE)
        # pick the block that looks like code
        code = max(code, key=len)
    ans = _try_exec_answer(code, env)
    if ans is not None:
        return ans

    # Attempt 2: ask directly, but request just the final answer.
    direct = env.small(task.strip() + "\n\nReply with only the final answer, nothing else.")
    return direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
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
