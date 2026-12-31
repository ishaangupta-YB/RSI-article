
"""Version 1: solve() asks the small model to write Python code, runs it, returns stdout."""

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
    """Pull the first runnable Python code block out of a reply (or the whole reply)."""
    candidates = []
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        candidates.append(parts[0].split(FENCE, 1)[0])
    # also try generic fences
    if FENCE in reply:
        chunks = reply.split(FENCE)
        for i in range(1, len(chunks), 2):
            body = chunks[i]
            if body.startswith("python"):
                body = body[len("python"):]
            candidates.append(body)
    candidates.append(reply)
    for c in candidates:
        c = c.strip()
        if not c:
            continue
        try:
            compile(c, "prog.py", "exec")
            return c
        except (SyntaxError, ValueError):
            continue
    return None


CODE_PROMPT = """Write a short Python 3 program that solves the task below and prints ONLY the final answer to stdout (no extra explanation, no labels, no quotes).

Rules:
- Use only the standard library.
- Do the computation in code; never guess or do arithmetic in your head.
- Print exactly what the task asks for (e.g. a reduced fraction like 1/60, a decimal, a hex value like 0x29eed, a reversed word, a comma-separated list with ", " separators, a plain integer).
- Do not print units or extra words unless the task asks for them.
- Wrap the program in a single ```python code block.

TASK:
{task}
"""


def solve(task, env):
    """Answer one task by asking the small model for code, running it, and returning stdout."""
    prompt = CODE_PROMPT.format(task=task)
    for attempt in range(3):
        try:
            reply = env.small(prompt, temperature=0.0, max_tokens=400)
        except Exception:
            break
        code = extract_code(reply)
        if not code:
            # ask again more plainly
            prompt = prompt + "\n\nRemember: reply with ONE ```python code block that prints only the answer."
            continue
        try:
            res = env.python(code, stdin="")
        except Exception:
            res = {"stdout": "", "stderr": "exec failed"}
        out = (res.get("stdout") or "").strip()
        err = (res.get("stderr") or "").strip()
        if out and not err:
            return out.splitlines()[-1].strip() if "\n" in out else out
        if out:
            # partial success: return first non-empty line
            for line in out.splitlines():
                if line.strip():
                    return line.strip()
        # otherwise retry with error feedback
        if err:
            prompt = CODE_PROMPT.format(task=task) + (
                "\n\nYour previous program failed with:\n" + err[:400] +
                "\n\nFix it. Reply with ONE ```python code block that prints only the answer."
            )
    # Fallback: ask the small model directly
    try:
        return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200).strip()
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
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        return extract(env.big(prompt))
    except Exception:
        return source
