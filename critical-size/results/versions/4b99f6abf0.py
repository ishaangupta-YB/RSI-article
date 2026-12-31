
"""Version 1: solve() writes and runs a Python program instead of asking the small model for the answer directly."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a Python program out of a reply (fenced or bare)."""
    if FENCE in reply:
        parts = reply.split(FENCE + "python")[1:]
        if not parts:
            parts = reply.split(FENCE)[1:]
        for p in parts:
            b = p.split(FENCE, 1)[0]
            if "print" in b:
                return b.strip()
    return reply.strip()


def solve(task, env):
    """Answer one task by having the small model write a program, then running it."""
    prompt = (
        "Write a short Python program that computes the answer to the task below and prints ONLY the answer.\n"
        "Use exact integer arithmetic. Do not print explanations or units unless the task asks for them.\n"
        "The program must be self-contained (standard library only) and end with a print(...).\n\n"
        "TASK:\n" + task + "\n\nReply with only a Python code block."
    )
    code = extract_code(env.small(prompt, max_tokens=400))
    try:
        compile(code, "prog.py", "exec")
    except (SyntaxError, ValueError):
        code = None

    if code:
        out = env.python(code)
        stdout = (out.get("stdout") or "").strip()
        if stdout:
            # take the last non-empty line as the answer
            lines = [l.strip() for l in stdout.splitlines() if l.strip()]
            if lines:
                return lines[-1]

    # Fallback: ask the small model directly for the answer.
    return env.small(task + "\n\nReply with only the final answer.", max_tokens=200).strip()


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
