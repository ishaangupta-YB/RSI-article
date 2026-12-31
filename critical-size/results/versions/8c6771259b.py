
"""Version 1: use the small model to write a Python program, then run it. Fall back to direct answer."""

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
    """Pull a Python code block out of a reply (any fence, or raw)."""
    if FENCE in reply:
        parts = reply.split(FENCE)
        # blocks at odd indices, possibly with a language tag
        for i in range(1, len(parts), 2):
            block = parts[i]
            if "\n" in block:
                first, rest = block.split("\n", 1)
                if first.strip() and " " not in first.strip() and "(" not in first.strip():
                    block = rest
            try:
                compile(block, "prog.py", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def solve(task, env):
    """Answer one task: ask the small model for a Python program, run it, fall back to direct answer."""
    prog_prompt = (
        "Write a short Python program that solves the task below. "
        "The program must read the task text from standard input (sys.stdin.read()) and print ONLY the final answer. "
        "Use only the standard library. No explanations, just one ```python code block.\n\n"
        "TASK:\n" + task
    )
    try:
        reply = env.small(prog_prompt, temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = extract_code(reply) if reply else None
    if code:
        try:
            res = env.python(code, stdin=task)
            out = (res.get("stdout") or "").strip()
            if out:
                return out
        except Exception:
            pass
    # Fallback: ask directly
    try:
        ans = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200)
        return (ans or "").strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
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
