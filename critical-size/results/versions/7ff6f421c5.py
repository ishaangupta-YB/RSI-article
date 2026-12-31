
"""Version 5: write a solver program with the small model, run it, and verify results
with cheap Python checks. Falls back to careful direct reasoning prompts."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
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


def extract_code(reply):
    """Extract a python code block from a reply (for solver programs)."""
    if reply is None:
        return None
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE, 1)[0]
            try:
                compile(code, "solver.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    if FENCE in reply:
        parts = reply.split(FENCE)[1:]
        for i in range(0, len(parts) - 1, 2):
            code = parts[i + 1]
            try:
                compile(code, "solver.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "solver.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def run_code(env, code):
    """Run a solver program and return its stdout lines (cleaned)."""
    if not code:
        return []
    try:
        res = env.python(code)
    except Exception:
        return []
    out = (res.get("stdout") or "").strip()
    if not out:
        return []
    return [l.strip() for l in out.splitlines() if l.strip()]


def looks_like_answer(s):
    """Cheap sanity filter: reject code, explanations, and empty strings."""
    if not s:
        return False
    s = s.strip()
    if not s:
        return False
    bad_starts = ("```", "def ", "import ", "print(", "Here", "The answer is", "Answer:")
    for b in bad_starts:
        if s.startswith(b):
            return False
    if len(s) > 2000:
        return False
    return True


def solve(task, env):
    """Answer one task by asking the small model to write a Python program that computes it."""
    prompt = (
        "Write a short Python 3 program that solves the task below and prints ONLY the final answer "
        "(no explanation, no quotes, no extra text) to stdout. Use only the standard library. "
        "Be careful with arithmetic, bases, big integers, exact fractions, and edge cases. "
        "If the task is a word problem, reason step by step in code before printing. "
        "If the task asks for text (decryption, translation, etc.), implement the transformation in code.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    lines = run_code(env, code)
    if lines:
        ans = lines[-1]
        if looks_like_answer(ans):
            return ans

    # Second attempt: ask for a program again but with a hint to double-check.
    prompt2 = (
        "Write a Python 3 program that solves the task below and prints ONLY the final answer to stdout. "
        "Think carefully about the problem statement and handle edge cases. "
        "Use only the standard library. Do not print anything else.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = extract_code(reply2)
    lines2 = run_code(env, code2)
    if lines2:
        ans = lines2[-1]
        if looks_like_answer(ans):
            return ans

    # Fallback: ask the model directly for the answer.
    reply3 = env.small(
        "Solve this task carefully. Think step by step, then reply with ONLY the final answer, nothing else.\n\n"
        + task,
        temperature=0.0,
        max_tokens=300,
    )
    if reply3:
        r = reply3.strip()
        # take last non-empty line if multi-line
        lines3 = [l.strip() for l in r.splitlines() if l.strip()]
        if lines3:
            return lines3[-1]
        return r
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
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
