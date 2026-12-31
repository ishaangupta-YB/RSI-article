
"""Version 2: use the small model to write a Python program, then run it, with verification."""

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
    """Extract a Python code block from a model reply, or the whole reply."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        blocks = [p.split(FENCE, 1)[0] for p in parts]
        for b in blocks:
            try:
                compile(b, "prog.py", "exec")
            except (SyntaxError, ValueError):
                continue
            if "print" in b:
                return b
        return blocks[0]
    if FENCE in reply:
        parts = reply.split(FENCE)[1:]
        for b in parts:
            try:
                compile(b, "prog.py", "exec")
            except (SyntaxError, ValueError):
                continue
            if "print" in b:
                return b
    return reply


def ask_for_program(task, env):
    prompt = (
        "Write a short Python program that solves the task below and prints ONLY the final answer.\n"
        "Use the standard library. Do not use input(); hardcode the data from the task.\n"
        "The program must print exactly the expected answer format (no extra words or explanation).\n"
        "Be careful with arithmetic: use Python to compute it, never guess numbers.\n"
        "Read the task very carefully. Watch for trick wording (e.g. 'how many X does person Y have' "
        "when the list describes someone else), probabilities (exact fractions, not counts), "
        "letter counting (case-insensitive unless stated), and ordering requirements (reverse, sort, etc.).\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    return code


def ask_direct(task, env):
    prompt = (
        "Solve the task below. Think carefully about trick wording, probabilities, counting, and ordering.\n"
        "Reply with only the final answer, nothing else.\n\n"
        "TASK:\n" + task
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=200)
    return reply.strip()


def clean_answer(text):
    text = text.strip()
    for prefix in ("Answer:", "answer:", "Output:", "output:", "Result:", "result:"):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.strip("`").strip()
        if text.startswith("python"):
            text = text[len("python"):].strip()
    return text.strip()


def plausible(out):
    """Reject obviously broken outputs."""
    if not out:
        return False
    low = out.lower()
    if low in ("none", "null", "error", "nan"):
        return False
    if "traceback" in low:
        return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []

    # Strategy 1: ask the small model to write a program, then run it.
    try:
        code = ask_for_program(task, env)
        if code and "print" in code:
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            err = (result.get("stderr") or "").strip()
            if out and not err:
                candidates.append(clean_answer(out.splitlines()[-1] if "\n" in out else out))
    except Exception:
        pass

    # Strategy 2: ask the small model directly.
    try:
        ans = ask_direct(task, env)
        if ans:
            candidates.append(clean_answer(ans))
    except Exception:
        pass

    # Prefer the first plausible candidate (program output first).
    for c in candidates:
        if plausible(c):
            return c
    return candidates[0] if candidates else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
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
