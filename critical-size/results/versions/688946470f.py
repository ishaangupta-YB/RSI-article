
"""Version 2: better prompting, retries, and self-verification."""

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


def try_code(env, reply):
    """Extract and run code from a reply. Return output or None."""
    if not reply:
        return None
    code = None
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif reply.strip().startswith("```"):
        code = reply.split("```", 2)[2].rsplit("```", 1)[0]
    elif reply.strip():
        # might be bare code
        stripped = reply.strip()
        if "print" in stripped or "def " in stripped:
            code = stripped
    if code:
        out = run_code(env, code)
        if out is not None and out != "" and len(out) <= 300:
            return out
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Ask for a Python program with strong instructions
    prompt1 = (
        "Write a Python program that solves this task and prints ONLY the final answer.\n"
        "Be careful with arithmetic. Use Python's built-in capabilities.\n"
        "The program must be self-contained and print the answer with print().\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a Python code block."
    )
    reply1 = env.small(prompt1, max_tokens=400)
    out = try_code(env, reply1)
    if out:
        return out

    # Strategy 2: Ask the small model directly, carefully
    prompt2 = (
        "TASK:\n" + task + "\n\n"
        "Think step by step, then reply with ONLY the final answer on the last line."
    )
    direct = env.small(prompt2, max_tokens=350)
    if direct and direct.strip():
        # take last non-empty line
        lines = [l.strip() for l in direct.strip().splitlines() if l.strip()]
        if lines:
            return lines[-1]

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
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
