
"""Version 1: solve() writes and runs a Python program instead of guessing."""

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


def extract_code(reply):
    """Pull a plain python program out of a reply (any code block, or the whole text)."""
    if FENCE in reply:
        parts = reply.split(FENCE)
        # odd indices are the contents of code blocks
        cands = [parts[i].split("\n", 1)[1] if "\n" in parts[i] else parts[i] for i in range(1, len(parts), 2)]
        for c in cands:
            c = c.rsplit(FENCE, 1)[0] if c.endswith(FENCE) else c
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
- Print the final answer in the exact format the task asks for (e.g. a reduced fraction like 3/8, an integer, a decimal).
- The program must be complete and runnable as-is.

TASK:
{task}

Reply with one ```python code block containing the program."""


def solve(task, env):
    """Answer one task by writing and running a small program, with a direct fallback."""
    fallback = None
    try:
        reply = env.small(WRITER_PROMPT.format(task=task), temperature=0.0, max_tokens=380)
        code = extract_code(reply)
        if code:
            res = env.python(code)
            out = (res.get("stdout") or "").strip()
            err = (res.get("stderr") or "").strip()
            if out and not err:
                return out.splitlines()[-1].strip() if "\n" in out else out
            if out:
                fallback = out.splitlines()[-1].strip() if "\n" in out else out
    except Exception:
        pass

    # Second try: ask the small model to answer directly.
    try:
        direct = env.small(
            task + "\n\nWork it out carefully, then reply with ONLY the final answer (no explanation).",
            temperature=0.0, max_tokens=200,
        ).strip()
        if direct:
            return direct.splitlines()[-1].strip()
    except Exception:
        pass

    return fallback or ""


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
