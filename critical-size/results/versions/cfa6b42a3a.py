
"""Version 1: solve() asks the small model to write a Python program that
computes the answer, runs it, retries once on failure, then falls back to
asking the small model directly. Also tries a direct local computation for
pure arithmetic expressions before spending model calls."""

FENCE = "`" * 3

import re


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


def try_arithmetic(task):
    """If the task is (or contains) a pure arithmetic expression, compute it locally."""
    # Strip common wrappers and take the last line that looks like math.
    for line in reversed(task.strip().splitlines()):
        expr = line.strip().rstrip(".")
        expr = expr.strip("() \t")
        if re.fullmatch(r"[\d\sxa-fA-F+\-*/^().,]+", expr) and re.search(r"\d", expr) and re.search(r"[+\-*/^]", expr):
            try:
                e = expr.replace("^", "**")
                val = eval(e, {"__builtins__": {}}, {})
                if isinstance(val, bool):
                    return str(int(val))
                if isinstance(val, float) and val.is_integer():
                    return str(int(val))
                return str(val)
            except Exception:
                continue
    return None


CODE_PROMPT = (
    "Write a short Python 3 program that computes the answer to the task below "
    "and prints it (and nothing else) with print().\n"
    "Compute everything in code; never guess. Use int(s, base), bin(), str.count(), "
    "bit_count() or bin(x).count('1'), etc. where useful.\n"
    "Print the final answer in the exact format the task asks for.\n\n"
    "TASK: {task}\n\n"
    "Reply with only a ```python code block containing the program."
)


def run_code(code, env):
    """Run a candidate program; return its stdout if it ran and printed something."""
    try:
        r = env.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if not out and r.get("stderr"):
        return None
    return out if out else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 0) Pure arithmetic: compute locally, no model calls.
    local = try_arithmetic(task)
    if local is not None:
        return local

    # 1) Ask the small model to write a program that computes the answer.
    prompt = CODE_PROMPT.format(task=task)
    reply = env.small(prompt)
    code = None
    if FENCE + "python" in reply:
        try:
            code = reply.split(FENCE + "python")[1].split(FENCE)[0]
        except Exception:
            code = None
    elif FENCE in reply:
        try:
            code = reply.split(FENCE)[1].split(FENCE)[0]
        except Exception:
            code = None
    if code:
        out = run_code(code, env)
        if out is not None:
            return out

    # 2) One retry with a plainer prompt.
    reply2 = env.small(
        "Task: " + task + "\n\n"
        "Reply with only a ```python code block containing a Python 3 program that "
        "prints the answer (nothing else). Do the computation in the code."
    )
    code2 = None
    if FENCE + "python" in reply2:
        try:
            code2 = reply2.split(FENCE + "python")[1].split(FENCE)[0]
        except Exception:
            code2 = None
    if code2:
        out = run_code(code2, env)
        if out is not None:
            return out

    # 3) Fallback: ask the small model directly for the answer.
    return env.small(
        task + "\n\nWork carefully step by step, then reply with only the final answer."
    )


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
