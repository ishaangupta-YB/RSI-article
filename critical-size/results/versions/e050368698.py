
"""Version 1: solve() tries to have the small model write a Python program
that computes the answer, runs it, and falls back to asking directly."""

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
    """Pull the first python code block out of a model reply."""
    if FENCE + "python" not in reply:
        return ""
    body = reply.split(FENCE + "python", 1)[1]
    if FENCE in body:
        body = body.split(FENCE, 1)[0]
    lines = body.split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def run_program(task, env):
    """Ask the small model for a program that prints the answer, then run it."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that solves the task "
        "below and prints exactly the final answer and nothing else: just the answer "
        "value itself, with no words, no units, no explanation. The program must not "
        "read any input. Compute the answer with code rather than guessing.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with one " + FENCE + "python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    if not code.strip():
        return None
    result = env.python(code)
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    if err or not out:
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def direct_answer(task, env):
    reply = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=200,
    )
    return reply.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    if any(c.isdigit() for c in task):
        answer = run_program(task, env)
        if answer is not None:
            return answer
    return direct_answer(task, env)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    history = report.get("history", [])
    hist_text = ""
    if history:
        hist_text = "\n\nPRIOR ATTEMPTS (scores): " + ", ".join(
            str(h.get("score", "?")) for h in history
        )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just these specific tasks.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + hist_text
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
