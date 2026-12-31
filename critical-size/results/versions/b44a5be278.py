
"""Version 2: keeps the interpreter-does-the-math strength, but fixes the
decision logic. solve() now gets BOTH a program answer and a direct answer,
then picks: numeric answers come from the program (never trust mental math),
word/list answers come from the direct reply (better at language tasks).
Program retries include the interpreter's stderr so crashes get fixed."""


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    fence = "`" * 3
    parts = reply.split(fence + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(fence + "python").join(parts).rsplit(fence, 1)[0]] + [
        p.split(fence, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a runnable Python program out of a model reply."""
    fence = "`" * 3
    if fence in reply:
        parts = reply.split(fence)
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b.startswith("python"):
                b = b[len("python"):]
            b = b.strip("\n").strip()
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    r = reply.strip()
    if r.startswith(fence):
        r = r.lstrip(fence)
        if r.startswith("python"):
            r = r[len("python"):]
        r = r.rsplit(fence, 1)[0]
    try:
        compile(r, "prog.py", "exec")
        return r
    except (SyntaxError, ValueError):
        return None


def clean(ans):
    """Tidy a candidate answer: strip quotes, trailing periods, whitespace."""
    if ans is None:
        return None
    a = ans.strip().strip('"').strip("'").strip()
    while a.endswith("."):
        a = a[:-1].rstrip()
    return a


def is_number(s):
    try:
        float(s.replace(",", ""))
        return True
    except (ValueError, AttributeError):
        return False


def run_program(task, env, extra="", err=""):
    """Ask the small model for a program, run it, return printed answer or None."""
    prompt = (
        "Write a short Python 3 program (standard library only, no input(), "
        "no files, no randomness unless the task demands it) that solves this "
        "task and prints ONLY the final answer on one line - no explanation, "
        "no labels, no code fences.\n\nTASK:\n" + task + "\n\n"
        "Compute the answer in code (do the arithmetic, counting, searching or "
        "simulation in Python, do not do math in your head). If the task asks "
        "for a specific format (hex like 0x1F, reduced fraction like 3/4, a "
        "plain number, a word), print the answer in exactly that format. "
        "Handle every element of the input; never drop items from a list. "
        + extra
        + ("\n\nThe previous attempt crashed with this error:\n" + err if err else "")
    )
    code = extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    if not code:
        return None
    try:
        r = env.python(code)
    except Exception:
        return None
    err = (r.get("stderr") or "").strip().splitlines()
    err = err[-1] if err else ""
    out = (r.get("stdout") or "").strip()
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return ("__CRASH__", err) if err else None
    return lines[-1]


def direct_answer(task, env):
    """Ask the small model the task directly and clean its reply."""
    reply = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0, max_tokens=400,
    )
    lines = [ln.strip() for ln in (reply or "").splitlines() if ln.strip()]
    return clean(lines[-1]) if lines else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: program computes the answer.
    prog = run_program(task, env)
    if isinstance(prog, tuple):  # program crashed; one retry with the error
        prog = run_program(task, env, extra="NOTE: a previous attempt failed; "
                           "fix the bug and make sure it prints the final answer.",
                           err=prog[1])
        if isinstance(prog, tuple):
            prog = None
    # Attempt 2: direct answer from the small model.
    direct = direct_answer(task, env)
    prog = clean(prog)

    if prog is None:
        if direct is not None:
            return direct
        # Last resort: one more program attempt.
        p = run_program(task, env, extra="NOTE: previous attempts failed; "
                        "double-check the logic and output format.")
        return clean(p) if not isinstance(p, tuple) else (direct or "")
    if direct is None:
        return prog
    # Both answers exist. If they agree, the direct reply's wording is more
    # likely to match the requested format, so prefer it.
    if prog.lower() == direct.lower():
        return direct
    # Numeric answers: trust the program, never mental math.
    if is_number(prog):
        return prog
    # Word/list answers: trust the direct reply, it follows instructions better.
    return direct


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: "
        + str(r["got"]) for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "The current solve() gets both a program-computed answer and a direct answer "
        "from the small model, prefers the program for numeric answers and the direct "
        "reply for word answers, and retries crashed programs with their stderr. Keep "
        "the strength (never trust the small model's mental arithmetic), but fix "
        "whatever made tasks below fail: wrong output format, program errors, bad "
        "code extraction, or tasks that need a different strategy.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Limits per task: at most 3 env.small calls "
        "(400 tokens each), at most 6 env.python runs.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one " + "`" * 3 + "python code block."
    )
    return extract(env.big(prompt))
