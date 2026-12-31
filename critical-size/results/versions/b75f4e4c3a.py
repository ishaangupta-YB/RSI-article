
"""Version 2: write small Python programs to solve tasks; verify and fall back carefully."""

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


def _run_program(code, env):
    """Run code, returning (stdout, stderr) strings."""
    try:
        result = env.python(code)
    except Exception as e:
        return "", str(e)
    return (result.get("stdout") or "").strip(), (result.get("stderr") or "").strip()


def _looks_plausible(task, out):
    """Cheap sanity checks to reject obviously wrong outputs."""
    if not out:
        return False
    low = task.lower()
    # If task asks for a fraction, output should look like a/b
    if "fraction" in low or "reduced fraction" in low:
        if "/" not in out:
            return False
    # If task asks for a single word / one word
    if "one word" in low or "single word" in low:
        if len(out.split()) != 1:
            return False
    # If task says comma-separated list
    if "comma-separated" in low or "comma separated" in low:
        if "," not in out:
            return False
    # Purely numeric task
    if "how many" in low or "how much" in low or "total" in low:
        # allow numbers with commas or decimals
        cleaned = out.replace(",", "").replace(".", "").replace("-", "").strip()
        if cleaned and not cleaned.isdigit() and " " not in out:
            return False
    # Caesar cipher: expected uppercase-ish letters/spaces
    if "caesar" in low or "decrypt" in low:
        if any(c.isdigit() for c in out):
            return False
    return True


def solve(task, env):
    """Answer one task by writing and running a small Python program."""
    prompt = (
        "Write a short, correct Python 3 program that solves the task below. "
        "The program must print ONLY the final answer to stdout (no extra text, no explanation, no prompts). "
        "Use the standard library only. Do not read input; the task data is already in the problem. "
        "Be careful with arithmetic and spelling - use Python to compute, not memory. "
        "If the task asks for a specific format (e.g. a reduced fraction, a comma-separated list, one word), "
        "make the program print exactly that format.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with a single ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    if code:
        out, err = _run_program(code, env)
        if out and _looks_plausible(task, out):
            return out
        if out and not err:
            return out
    # Fallback: ask the small model directly for the answer
    reply2 = env.small(
        task + "\n\nThink step by step briefly, then reply with ONLY the final answer, nothing else.",
        temperature=0.0,
        max_tokens=250,
    )
    ans = reply2.strip()
    # Try to extract the last non-empty line if the model added explanation
    lines = [l.strip() for l in ans.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return ans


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
