
"""Version 2: solve() writes and runs Python programs, with verification and self-repair."""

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
    "For probabilities given as fractions, print the reduced fraction like 5227/18000, not a decimal. "
    "For probabilities given as decimals, print the decimal like 0.09375. "
    "Use fractions.Fraction and itertools for exact counting. "
    "Be careful with word problems: read the question carefully and count the right things."
)


def _clean(text):
    """Strip code fences / whitespace from a generated program."""
    t = text.strip()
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
        return None
    try:
        out = env.python(code, stdin=stdin)
    except Exception:
        return None
    if not isinstance(out, dict):
        return None
    stdout = (out.get("stdout") or "").strip()
    if out.get("stderr") and not stdout:
        return None
    if not stdout:
        return None
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    return lines[-1] if lines else None


def _wants_fraction(task):
    t = task.lower()
    return ("fraction" in t) or ("/" in task and "probability" in t) or ("reduced" in t)


def _wants_decimal(task):
    t = task.lower()
    return ("decimal" in t) or ("0." in task)


def _normalize(ans, task):
    """Normalize answer format to match what the task asks for."""
    if ans is None:
        return None
    ans = ans.strip().strip('"').strip("'")
    # If task wants a fraction and we got a decimal, try to convert
    if _wants_fraction(task) and "." in ans and "/" not in ans:
        try:
            from fractions import Fraction
            f = Fraction(ans).limit_denominator(10**9)
            return f"{f.numerator}/{f.denominator}"
        except Exception:
            pass
    # If task wants a decimal and we got a fraction, convert
    if _wants_decimal(task) and "/" in ans and "." not in ans:
        try:
            from fractions import Fraction
            f = Fraction(ans)
            return repr(float(f))
        except Exception:
            pass
    return ans


def _verify(task, ans, env):
    """Ask the small model whether the answer looks right. Returns True/False/None."""
    prompt = (
        "TASK: " + task + "\n\n"
        "PROPOSED ANSWER: " + str(ans) + "\n\n"
        "Is this answer correct? Think carefully about the task, especially word problems "
        "and counting problems. Reply with only YES or NO."
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=80)
    except Exception:
        return None
    r = (reply or "").strip().upper()
    if r.startswith("YES"):
        return True
    if r.startswith("NO"):
        return False
    return None


def solve(task, env):
    """Answer one task by writing and running a Python program."""
    prompt = (
        "Write a Python 3 program that solves this task and prints only the final answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400, system=SOLVE_SYSTEM)
    ans = _run_program(reply, env)
    if ans is not None:
        ans = _normalize(ans, task)
        # Verify; if clearly wrong, retry
        v = _verify(task, ans, env)
        if v is not False:
            return ans

    # Retry with a stronger hint, including the previous wrong answer.
    hint = (
        "Your previous program printed: " + str(ans) + "\n"
        "That is WRONG. Re-read the task very carefully.\n"
        "Write a NEW program that definitely prints the final answer with print(). "
        "Keep it short and simple. Double-check counting and arithmetic. "
        "For word problems, list each item and its count explicitly in the code.\n\n"
        "TASK:\n" + task
    )
    reply2 = env.small(hint, temperature=0.3, max_tokens=400, system=SOLVE_SYSTEM)
    ans2 = _run_program(reply2, env)
    if ans2 is not None:
        ans2 = _normalize(ans2, task)
        return ans2

    if ans is not None:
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
    wrong = [r for r in report["results"] if not r["correct"]][:4]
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
