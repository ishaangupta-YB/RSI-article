
"""Version 1: solve() computes answers programmatically instead of trusting the weak model's arithmetic."""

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


def run_code(env, code, stdin=""):
    try:
        r = env.python(code, stdin)
        if r["stderr"]:
            return None
        return r["stdout"].strip()
    except Exception:
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Ask the small model to write a Python program that solves the task,
    # then run it. This handles arithmetic, base conversion, bit manipulation, etc.
    prompt = (
        "Write a short Python program that solves the following task and prints the answer.\n"
        "Print ONLY the final answer, nothing else.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only Python code in a ```python block."
    )
    reply = env.small(prompt, max_tokens=400)
    code = None
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif reply.strip():
        code = reply.strip()
    if code:
        out = run_code(env, code)
        if out is not None and out != "":
            # sanity: don't return something absurdly long
            if len(out) <= 200:
                return out

    # Strategy 2: Ask the small model directly for the answer.
    direct = env.small(task + "\n\nReply with only the final answer.", max_tokens=350)
    if direct and direct.strip():
        return direct.strip()

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r.get("got") or "") +
        ("\nERROR: " + r["error"] if r.get("error") else "")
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
