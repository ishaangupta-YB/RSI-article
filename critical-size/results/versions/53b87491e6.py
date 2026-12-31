
"""Version 1. Uses Python to actually compute answers instead of asking the weak model."""

FENCE = "`" * 3

# Heuristic patterns that indicate we should run Python rather than just ask.
COMPUTE_HINTS = [
    "0x", "hex", "base-", "convert", "binary", "bits", "1 bits", "ones",
    "dice", "odds", "probability", "fraction", "sum", "product", "multiply",
    "solve", "equation", "compute", "calculate", "how many", "count",
    "*", "+", "-", "/", "%", "^", "**",
]


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _looks_numeric(task):
    t = task.lower()
    return any(h in t for h in COMPUTE_HINTS)


def _try_python(task, env):
    """Ask the small model to write a short Python program that prints the answer."""
    prompt = (
        task
        + "\n\nWrite a short Python program that computes the answer and prints ONLY the final answer "
        "to stdout (no extra text). The program must run under Python 3 standard library only."
    )
    try:
        code = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    # Extract code block if present
    if FENCE in code:
        parts = code.split(FENCE)
        # take the first non-python-tagged or python-tagged chunk
        chunks = []
        for i in range(1, len(parts), 2):
            chunks.append(parts[i])
        # Prefer a chunk that looks like code
        for c in chunks:
            c2 = c
            if c2.strip().startswith("python"):
                c2 = c2.strip()[6:]
            chunks.append(c2)
        code_candidates = chunks
    else:
        code_candidates = [code]
    for cand in code_candidates:
        cand = cand.strip()
        if not cand:
            continue
        # Basic sanity: must look like a program
        if "print" not in cand and "return" not in cand:
            continue
        try:
            compile(cand, "gen.py", "exec")
        except (SyntaxError, ValueError):
            continue
        try:
            res = env.python(cand, stdin="")
        except Exception:
            continue
        out = (res.get("stdout") or "").strip()
        if out:
            # Take the last non-empty line
            lines = [l for l in out.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, if it looks computational, try to compute it with Python.
    if _looks_numeric(task):
        ans = _try_python(task, env)
        if ans:
            return ans
    # Fallback: ask the small model directly.
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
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
