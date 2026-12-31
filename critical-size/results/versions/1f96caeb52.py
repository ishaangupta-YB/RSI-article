
"""Version 2: write small Python programs to solve tasks instead of guessing."""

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
    """Extract a Python code block from a small-model reply."""
    if FENCE in reply:
        parts = reply.split(FENCE)
        best = None
        for i in range(1, len(parts), 2):
            block = parts[i]
            nl = block.find("\n")
            if nl != -1 and block[:nl].strip().lower() in ("python", "py", "python3"):
                block = block[nl + 1:]
            try:
                compile(block, "x.py", "exec")
            except (SyntaxError, ValueError):
                continue
            if best is None or len(block) > len(best):
                best = block
        if best is not None:
            return best
    try:
        compile(reply, "x.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def normalize_answer(s):
    """Normalize an answer string for comparison: strip, collapse whitespace."""
    return " ".join(s.strip().split())


def solve(task, env):
    """Answer one task by writing and running a small Python program."""
    t = task.lower()

    # Detect hex output requirement
    wants_hex = ("hexadecimal" in t or "hex " in t or "0x" in task) and "convert" not in t

    prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must print ONLY the final answer to stdout (no extra text, no explanation). "
        "Use the standard library only. Do not read input; the task data is already in the problem.\n"
        "Be very careful with arithmetic and with counting. Use code to compute, never guess.\n"
        "If the answer is a hexadecimal value, print it with the 0x prefix (negative as -0x...).\n"
        "If the answer is a probability, print a decimal number with full precision.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with a single ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    out = None
    if code:
        result = env.python(code)
        stdout = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if stdout:
            out = stdout
    if out is None:
        # fallback: ask the small model directly
        reply2 = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0,
            max_tokens=200,
        )
        out = reply2.strip()

    # If hex expected but missing prefix, add it
    if wants_hex:
        s = out.strip()
        if s and not s.lower().startswith(("0x", "-0x")):
            try:
                # try to interpret as hex digits
                int(s, 16)
                out = "0x" + s
            except ValueError:
                pass
    return out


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
