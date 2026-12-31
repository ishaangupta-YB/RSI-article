
"""Version 2: write and verify small Python programs; fall back to direct reasoning."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    blocks = []
    if FENCE + "python" in reply:
        joined = (FENCE + "python").join(parts).rsplit(FENCE, 1)[0]
        blocks.append(joined)
    blocks += [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0] if blocks else reply


def extract_code(reply):
    """Extract all valid Python code blocks from a small-model reply, largest first."""
    blocks = []
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            block = parts[i]
            nl = block.find("\n")
            if nl != -1 and block[:nl].strip().lower() in ("python", "py", "python3"):
                block = block[nl + 1:]
            try:
                compile(block, "x.py", "exec")
            except (SyntaxError, ValueError):
                continue
            blocks.append(block)
    else:
        try:
            compile(reply, "x.py", "exec")
            blocks.append(reply)
        except (SyntaxError, ValueError):
            pass
    blocks.sort(key=len, reverse=True)
    return blocks


def looks_like_code(text):
    """Heuristic: does this text look like a Python program rather than an answer?"""
    if not text:
        return False
    markers = ("def ", "print(", "import ", "for ", "while ", "if ", "return ", "=")
    hits = sum(1 for m in markers if m in text)
    return hits >= 2 and ("print(" in text or "def " in text)


def solve(task, env):
    """Answer one task by writing and running a small Python program."""
    prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must print ONLY the final answer to stdout (no extra text, no explanation). "
        "Use the standard library only. Do not read input; the task data is already in the problem.\n"
        "Be careful with arithmetic and do the computation in code, not in your head.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with a single ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    blocks = extract_code(reply)

    # Try each code block, prefer one that runs cleanly and prints something.
    for code in blocks:
        if not looks_like_code(code):
            continue
        result = env.python(code)
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out and not err:
            return out
        if out and err:
            # printed something but warned; trust stdout if it's a single clean line
            lines = [l for l in out.splitlines() if l.strip()]
            if len(lines) == 1:
                return lines[0].strip()

    # Fallback: ask the small model directly for the answer.
    reply2 = env.small(
        "Solve the task below. Think step by step, then give the final answer.\n"
        "Reply with only the final answer, nothing else.\n\n"
        "TASK:\n" + task,
        temperature=0.0,
        max_tokens=200,
    )
    ans = reply2.strip()
    # If the fallback reply is itself code, try running it.
    if looks_like_code(ans):
        for code in extract_code(ans):
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            if out:
                return out
    return ans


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
        + "\n\nAnalyze the failure modes and write a generally stronger solve(). "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
