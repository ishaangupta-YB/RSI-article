
"""Version 1: solve() asks the small model to write a Python program that
computes the answer, runs it (with one bug-fix retry), and only falls back to
asking the small model for the answer directly when no program works.
Computational tasks (arithmetic, bit ops, counting, probability) are thus done
by real code instead of unreliable mental arithmetic."""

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
    """Pull a Python program out of a small-model reply (first fenced block that compiles)."""
    parts = reply.split(FENCE)
    blocks = []
    for i in range(1, len(parts), 2):
        b = parts[i]
        if b[:6] == "python":
            b = b[6:]
            if b[:1] == "3": b = b[1:]
        blocks.append(b.strip())
    if not blocks:
        blocks = [reply.strip()]
    for b in blocks:
        try:
            compile(b, "task.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "print" in b:
            return b
    return blocks[0]


def program_prompt(task):
    return (
        "Write a complete, self-contained Python 3 program (standard library only) "
        "that computes the final answer to the task below and prints exactly that "
        "answer and nothing else: no labels, no explanation, no extra text. The "
        "program must print the answer in the exact format the task requests. Do "
        "the actual computation in code (do not hard-code a value you calculated "
        "in your head). If the task is not computational, just print the answer as "
        "a string literal.\n\nTask: " + task
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code = extract_code(env.small(program_prompt(task), max_tokens=400))
    for attempt in range(2):
        if not code:
            break
        run = env.python(code)
        out = (run.get("stdout") or "").strip()
        err = (run.get("stderr") or "").strip()
        if out and not err:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            if len(lines) == 1:
                return lines[0]
            return out
        if attempt == 0:
            fix = (
                "The following Python program is supposed to print the final answer "
                "to a task, but it fails or prints nothing. Fix it.\n\nProgram:\n"
                + code + "\n\nError/output:\n" + (err or "(empty)")
                + "\n\nTask it must answer: " + task
                + "\n\nReply with the corrected complete program in one "
                + FENCE + "python code block."
            )
            code = extract_code(env.small(fix, max_tokens=400))
    # Fallback: ask the small model directly.
    return env.small(task + "\n\nReply with only the final answer.").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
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
