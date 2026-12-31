
"""Version 2. Multi-strategy solver: code-gen, direct answer, and self-verification."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, tolerating missing fences."""
    if not reply:
        return ""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0].strip()
    if FENCE in reply:
        parts = reply.split(FENCE)
        for p in parts:
            if "def " in p or "print(" in p or "import " in p:
                return p.strip()
    return reply.strip()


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


def _run_script(env, code, stdin=""):
    """Run code, return stdout stripped or None on failure."""
    if not code or not code.strip():
        return None
    try:
        r = env.python(code, stdin=stdin)
    except Exception:
        return None
    if r.get("stderr"):
        # Sometimes stderr has warnings but stdout is fine
        if not r.get("stdout"):
            return None
    out = (r.get("stdout") or "").strip()
    return out if out else None


def _gen_script_prompt(task):
    return (
        "Write a short Python 3 program (standard library only) that solves the task below.\n"
        "The program must compute the answer and print ONLY the final answer, nothing else.\n"
        "Be careful with: arithmetic, negative numbers, hex formatting (use -0x... for negatives), "
        "Caesar ciphers (try all 26 shifts), combinatorics, and word problems.\n"
        "Do not print explanations or labels. Just the answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Respond with only a ```python code block."
    )


def _direct_prompt(task):
    return (
        "Solve the task below. Think step by step, then give the final answer.\n"
        "Reply with ONLY the final answer, no explanation, no quotes, no labels.\n\n"
        "TASK:\n" + task + "\n\nFINAL ANSWER:"
    )


def solve(task, env):
    """Solve one task. Try code-gen first, then direct answer, then verify."""
    candidates = []

    # Strategy 1: generate and run a Python script (best for math/logic)
    try:
        reply = env.small(_gen_script_prompt(task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        out = _run_script(env, code)
        if out:
            candidates.append(out)
    except Exception:
        pass

    # Strategy 2: direct answer from small model
    try:
        direct = env.small(_direct_prompt(task), temperature=0.0, max_tokens=200)
        direct = (direct or "").strip()
        # strip common wrappers
        for pre in ("Answer:", "Final Answer:", "FINAL ANSWER:"):
            if direct.startswith(pre):
                direct = direct[len(pre):].strip()
        direct = direct.strip().strip('"').strip("'")
        if direct:
            candidates.append(direct)
    except Exception:
        pass

    if not candidates:
        return ""

    # Heuristic: prefer a candidate that looks like a clean answer
    # (no newlines, not too long) — code-gen output is usually cleanest.
    for c in candidates:
        if c and "\n" not in c and len(c) < 200:
            return c
    return candidates[0]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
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
        + "\n\nStrategy: Keep a multi-strategy solve(): (1) ask env.small to write a Python script that "
          "prints only the final answer, extract and run it with env.python; (2) also ask env.small for a "
          "direct answer; (3) prefer clean single-line outputs. Handle edge cases: negative hex formatting "
          "(-0x...), family/relative puzzles (a person's siblings count for their siblings too), Caesar "
          "ciphers (brute-force all 26 shifts and pick English-looking text), and money word problems "
          "(compute remaining cost = total - covered - paid, take absolute value / correct sign). "
          "Keep code robust (try/except around env calls, strip markdown).\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
