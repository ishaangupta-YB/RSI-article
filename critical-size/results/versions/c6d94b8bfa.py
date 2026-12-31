
"""Version 1: solve() has the small model write a Python program, runs it, and returns its output. Falls back to direct answering."""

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


PROGRAM_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints exactly the final answer (and nothing else) with print().\n"
    "Rules:\n"
    "- Do the actual computation in code; never hardcode the answer without computing it.\n"
    "- For arithmetic with hex/binary literals, use Python's int operators and format the result as required.\n"
    "- For base conversions, implement them in code.\n"
    "- Print only the final answer string, with no extra text, no labels, no quotes.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one {fence}python code block containing the program."
)


def _run_program(task, env):
    """Have the small model write a program, run it, return cleaned stdout or None."""
    reply = env.small(PROGRAM_PROMPT.format(task=task, fence=FENCE))
    parts = reply.split(FENCE + "python")[1:]
    if not parts: return None
    code = parts[0].split(FENCE, 1)[0]
    try: compile(code, "task.py", "exec")
    except (SyntaxError, ValueError): return None
    out = env.python(code)
    text = (out.get("stdout") or "").strip()
    if not text and out.get("stderr"): return None
    return text or None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First try: small model writes a program that computes the answer.
    for _ in range(2):
        try:
            text = _run_program(task, env)
        except Exception:
            text = None
        if text:
            return text
    # Fallback: ask the small model directly (twice, prefer a short clean answer).
    best = None
    for _ in range(2):
        try:
            reply = env.small(task + "\n\nReply with only the final answer, nothing else.").strip()
        except Exception:
            reply = ""
        if reply:
            lines = [l.strip() for l in reply.splitlines() if l.strip()]
            if lines: return lines[-1]
            best = best or reply
    return best if best else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Hints: the small model is weak at arithmetic/spelling but decent at writing short Python programs, "
        "so solve() should usually make it write a program and run it with env.python, returning the program's stdout. "
        "Keep a direct-answer fallback. Respect the limits: at most 3 small calls and 6 python runs per task.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
