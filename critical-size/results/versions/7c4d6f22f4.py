
"""Version 1: solve() asks the small model to write a Python program, then runs it."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract a Python code block from a reply, or return the whole reply."""
    for fence in (FENCE + "python", FENCE):
        if fence in reply:
            parts = reply.split(fence)[1:]
            for p in parts:
                block = p.split(FENCE, 1)[0]
                try:
                    compile(block, "prog.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return reply


def solve(task, env):
    """Answer one task by asking the small model to write a program, then running it."""
    system = (
        "You write short Python programs that solve tasks and print only the final answer. "
        "Use only the standard library. Do not include explanations or extra output."
    )
    prompt = (
        "Write a Python program that solves the following task. "
        "The program must print only the final answer, with no extra text or labels.\n\n"
        "TASK:\n" + task + "\n\n"
        "Program:"
    )
    last_error = ""
    for attempt in range(2):
        if attempt == 0:
            p = prompt
        else:
            p = (
                "The previous program failed or produced no output. "
                "Error: " + last_error + "\n\n" + prompt
            )
        reply = env.small(p, temperature=0.0, max_tokens=350, system=system)
        code = extract_code(reply)

        # If the model just gave an answer directly (no code), return it.
        if "print" not in code and "def " not in code and "import" not in code:
            ans = reply.strip()
            if ans:
                return ans

        result = env.python(code)
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            if lines:
                return lines[-1]
        last_error = err or "empty output"

    # Fallback: ask directly for the answer.
    reply = env.small(
        task + "\n\nReply with only the final answer, no explanation.",
        temperature=0.0,
        max_tokens=100,
        system="You answer tasks concisely with only the final answer.",
    )
    return reply.strip()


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
    reply = env.big(prompt)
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
