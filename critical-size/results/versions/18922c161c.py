
"""Version 1: use the small model to write a Python program, then run it."""

FENCE = "`" * 3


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


def extract_code(reply):
    """Pull a Python program out of a small-model reply."""
    if FENCE in reply:
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            return parts[0].split(FENCE, 1)[0]
        parts = reply.split(FENCE)[1:]
        if parts:
            return parts[0].split(FENCE, 1)[0]
    # strip a leading "python" line if present
    lines = reply.splitlines()
    while lines and lines[0].strip().lower() in ("python", "```python"):
        lines = lines[1:]
    return "\n".join(lines)


def solve(task, env):
    """Answer one task by having the small model write and run a program."""
    prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must read nothing from stdin and print ONLY the final answer "
        "(no explanation, no units, no extra text). Use exact arithmetic where possible "
        "(fractions, integers) and print decimals without trailing zeros unless the task asks otherwise.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        compile(code, "prog.py", "exec")
        out = env.python(code)
        ans = (out.get("stdout") or "").strip()
        if ans:
            # keep only the last non-empty line if the program printed several
            lines = [l.strip() for l in ans.splitlines() if l.strip()]
            if lines:
                return lines[-1]
    except Exception:
        pass

    # Fallback: ask directly.
    try:
        reply = env.small(
            task + "\n\nReply with only the final answer, no explanation.",
            temperature=0.0,
            max_tokens=200,
        )
        ans = reply.strip()
        if ans:
            lines = [l.strip() for l in ans.splitlines() if l.strip()]
            if lines:
                return lines[-1]
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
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
