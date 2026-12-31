
"""Version 1: solve() answers directly, but double-checks numeric answers by writing and running a program."""

FENCE = "`" * 3


def extract(source_reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = source_reply.split(FENCE + "python")[1:]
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
    """Pull a runnable Python program out of a reply, if any."""
    if FENCE + "python" in reply:
        for part in reply.split(FENCE + "python")[1:]:
            code = part.split(FENCE, 1)[0]
            try:
                compile(code, "prog.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string.

    Strategy: the small model is weak at arithmetic, so if the task or the
    direct answer contains numbers, re-derive the answer by having the small
    model (which is decent at writing short programs) write a Python program
    and running it. Otherwise trust the direct answer.
    """
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=350,
    ).strip()

    numeric = bool(direct) and any(c.isdigit() for c in direct)
    task_has_numbers = any(c.isdigit() for c in task)

    if direct == "" or (numeric and task_has_numbers):
        program = env.small(
            "Write a complete, short Python 3 program that computes the answer to the task "
            "below and prints exactly the final answer on a single line, with no other output. "
            "Compute the answer with code; do not just print a guess.\n\nTASK: " + task,
            temperature=0.0,
            max_tokens=400,
        )
        code = extract_code(program)
        if code:
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            if out:
                lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
                if lines:
                    return lines[-1]
    return direct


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
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        "Notes on the tools: env.small is unreliable at mental arithmetic and spelling but decent at "
        "writing short Python programs; env.python runs a program (standard library only). "
        "The current strategy answers directly with env.small, but when the answer is numeric it "
        "re-derives the answer by having env.small write a Python program and running it with env.python. "
        "Consider keeping and strengthening this compute-when-numeric strategy, e.g. better program "
        "extraction, retries, or smarter routing between direct answers and computed answers.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
