
"""Version 2: program-writing with verification, retries, and a direct fallback."""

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
    """Pull a plain python program out of a reply (any code block, or the whole text)."""
    if not reply:
        return None
    if FENCE in reply:
        parts = reply.split(FENCE)
        # odd indices are the contents of code blocks
        cands = []
        for i in range(1, len(parts), 2):
            c = parts[i]
            if "\n" in c:
                c = c.split("\n", 1)[1]
            cands.append(c)
        for c in cands:
            try:
                compile(c, "prog.py", "exec")
                return c
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


WRITER_PROMPT = """Write a short Python 3 program that solves the task below and prints ONLY the answer to stdout (no explanation, no markdown).

Rules:
- Use only the standard library.
- Read nothing from stdin; the input is already in the task text, so hardcode it in the program.
- Compute the answer exactly (use fractions.Fraction for probabilities, integer math where possible, itertools/brute force for small combinatorics, etc.).
- Print the final answer in the exact format the task asks for (e.g. a reduced fraction like 3/8, an integer, a decimal, a comma-separated list).
- The program must be complete and runnable as-is.

TASK:
{task}

Reply with one ```python code block containing the program."""


DIRECT_PROMPT = """{task}

Work it out carefully, then reply with ONLY the final answer (no explanation)."""


def clean_answer(text):
    """Extract a single final answer line from model output."""
    if not text:
        return ""
    text = text.strip()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ""
    # Prefer a line that is not just punctuation/boilerplate
    for ln in reversed(lines):
        low = ln.lower()
        if low.startswith(("answer:", "final answer:", "result:")):
            return ln.split(":", 1)[1].strip()
    return lines[-1].strip()


def run_program(code, env):
    """Run code and return (stdout_answer, ok)."""
    try:
        res = env.python(code)
    except Exception:
        return None, False
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if not out:
        return None, False
    ans = out.splitlines()[-1].strip() if "\n" in out else out
    return ans, (not err)


def solve(task, env):
    """Answer one task by writing and running a small program, with retries and a direct fallback."""
    candidates = []

    # Attempt 1: write and run a program.
    try:
        reply = env.small(WRITER_PROMPT.format(task=task), temperature=0.0, max_tokens=380)
        code = extract_code(reply)
        if code:
            ans, ok = run_program(code, env)
            if ok and ans:
                return ans
            if ans:
                candidates.append(ans)
    except Exception:
        pass

    # Attempt 2: ask the small model to answer directly.
    try:
        direct = env.small(DIRECT_PROMPT.format(task=task), temperature=0.0, max_tokens=200)
        ans = clean_answer(direct)
        if ans:
            candidates.append(ans)
    except Exception:
        pass

    # Attempt 3: re-ask the writer with a hint to be careful about the exact output format.
    try:
        hint = task + "\n\nBe careful: the program must print ONLY the final answer in the exact format requested."
        reply = env.small(WRITER_PROMPT.format(task=hint), temperature=0.0, max_tokens=380)
        code = extract_code(reply)
        if code:
            ans, ok = run_program(code, env)
            if ok and ans:
                return ans
            if ans:
                candidates.append(ans)
    except Exception:
        pass

    return candidates[0] if candidates else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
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
