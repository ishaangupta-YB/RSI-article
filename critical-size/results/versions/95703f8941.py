
"""Version 1: general-purpose solver that writes and runs Python programs."""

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
    """Pull a python code block out of a small-model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body.strip()
    if FENCE in reply:
        parts = reply.split(FENCE)
        if len(parts) >= 3:
            return parts[1].strip()
    return reply.strip()


def clean(text):
    """Strip code fences and whitespace from a final answer."""
    t = text.strip()
    if t.startswith(FENCE):
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.rstrip().endswith(FENCE):
            t = t.rstrip()[:-len(FENCE)]
    return t.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        "Write a short Python program that solves the task below and prints ONLY the final answer "
        "(a single line, no explanation, no quotes, no code fences).\n"
        "Use exact integer arithmetic. Print the answer exactly as the task requests.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only the Python code."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    try:
        result = env.python(code)
        out = clean(result.get("stdout", ""))
        if out:
            return out
    except Exception:
        pass

    # Fallback: ask the small model directly, then clean up.
    fallback = env.small(
        task + "\n\nReply with only the final answer, no explanation.",
        temperature=0.0, max_tokens=200,
    )
    return clean(fallback)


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
