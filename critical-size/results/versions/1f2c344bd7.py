
"""Version 1: solve() now makes the small model write a Python program and runs
it with env.python, so arithmetic/counting is done by the interpreter instead of
the weak model's mental math. Falls back to asking the small model directly."""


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


def run_program(task, env, extra=""):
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
        + extra
    )
    code = extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    if not code:
        return None
    try:
        r = env.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if not out:
        return None
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return None
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    ans = run_program(task, env)
    if ans is not None:
        return ans
    # One retry, telling the model what went wrong.
    ans = run_program(
        task, env,
        extra="NOTE: a previous attempt failed; double-check the logic and the "
              "required output format, and make sure the program always prints "
              "the final answer.",
    )
    if ans is not None:
        return ans
    # Fallback: ask the small model directly.
    return env.small(task + "\n\nReply with only the final answer.",
                     temperature=0.0, max_tokens=400)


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
        "The current solve() asks a small model to write a Python program, runs it with "
        "env.python, and falls back to asking the small model directly. Keep that "
        "strength (never trust the small model's mental arithmetic), but fix whatever "
        "made tasks below fail: wrong output format, program errors, bad code "
        "extraction, or tasks that need a different strategy.\n"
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
