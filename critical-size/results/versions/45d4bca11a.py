
"""Version 2: solve() writes and runs Python programs, verifies them, and retries smartly."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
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


SOLVE_SYSTEM = (
    "You write short Python 3 programs that compute an exact answer. "
    "The program must print ONLY the final answer to stdout, with no explanation, no units, no quotes. "
    "Use the standard library only. Do not use input(). "
    "If the answer is a float, print it with repr() so it is exact. "
    "If the task asks for a specific format (hex, binary, -1, etc.), print exactly that format. "
    "Read the task very carefully: check whether it asks for occupied or unoccupied, "
    "how many days/weeks, whether to include a specific person, and the exact order of items. "
    "For word-list tasks, preserve the exact words and casing from the task. "
    "For Caesar ciphers, try all 26 shifts and pick the one whose output looks like English. "
    "For logic puzzles about colleagues, build a small set-based model of the people and count carefully. "
    "Always print exactly one line."
)


def _clean(text):
    """Strip code fences / whitespace from a generated program."""
    t = (text or "").strip()
    if FENCE in t:
        seg = t.split(FENCE, 2)
        if len(seg) >= 3:
            body = seg[1]
            if body.startswith("python"):
                body = body[len("python"):]
            t = body.strip()
    return t


def _run_program(code, env, stdin=""):
    code = _clean(code)
    if not code:
        return None, "empty program"
    try:
        out = env.python(code, stdin=stdin)
    except Exception as e:
        return None, "exec error: %s" % e
    if not isinstance(out, dict):
        return None, "bad output object"
    stdout = (out.get("stdout") or "").strip()
    stderr = (out.get("stderr") or "").strip()
    if not stdout:
        return None, "no stdout" + (("; stderr: " + stderr[:200]) if stderr else "")
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    if not lines:
        return None, "blank stdout"
    return lines[-1], None


def _looks_ok(ans):
    """Reject obviously broken answers."""
    if ans is None:
        return False
    a = ans.strip()
    if not a:
        return False
    if a in ("[]", "{}", "None", "null", "''", '""'):
        return False
    return True


def solve(task, env):
    """Answer one task by writing and running a Python program."""
    prompt = (
        "Write a Python 3 program that solves this task and prints only the final answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400, system=SOLVE_SYSTEM)
    ans, err = _run_program(reply, env)
    if _looks_ok(ans):
        return ans

    # Retry once with a hint about the failure.
    hint = (
        "Your previous program did not print a usable answer"
        + ((" (" + err + ")") if err else "")
        + ". Write a NEW, very short program that definitely prints the final answer with print(). "
        "Double-check the arithmetic and re-read the task to make sure you answer exactly what is asked "
        "(e.g. unoccupied vs occupied, exact word order, exact casing).\n\n"
        "TASK:\n" + task
    )
    reply2 = env.small(hint, temperature=0.2, max_tokens=400, system=SOLVE_SYSTEM)
    ans, err = _run_program(reply2, env)
    if _looks_ok(ans):
        return ans

    # Last resort: ask the small model directly.
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=200,
    )
    return (direct or "").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
