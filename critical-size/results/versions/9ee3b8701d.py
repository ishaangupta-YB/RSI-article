
"""Version 1: solve() writes and runs a Python program to compute the answer; falls back to asking directly."""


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


def strip_code(text):
    """Pull Python code out of a reply that may be fenced."""
    if FENCE in text:
        for marker in (FENCE + "python", FENCE):
            parts = text.split(marker)
            if len(parts) > 1:
                body = parts[1].rsplit(FENCE, 1)[0]
                return body.strip()
    return text.strip()


PROGRAM_PROMPT = (
    "Write a complete Python 3 program (standard library only, no input()) that computes "
    "the answer to the task below and prints exactly the final answer and nothing else "
    "(no explanation, no labels). Do the computation in code rather than in your head.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with the program in one {f}python code block."
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: have the small model write a program that computes the answer,
    # then actually run it. This handles arithmetic, base conversion, counting, etc.
    try:
        reply = env.small(PROGRAM_PROMPT.format(task=task, f=FENCE), max_tokens=400)
        code = strip_code(reply)
        run = env.python(code)
        out = (run.get("stdout") or "").strip()
        if out:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            if lines:
                return lines[-1]
    except Exception:
        pass
    # Attempt 2: ask the small model for the answer directly.
    try:
        return env.small(task + "\n\nReply with only the final answer.").strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Notes on the current design: solve() asks the small model to write a Python program that computes the answer, "
        "runs it with env.python, and returns the last line of stdout; if that fails it asks the small model directly. "
        "Improve this method: better prompts, better fallbacks, robust answer formatting, handling of tricky task types "
        "(word problems, logic puzzles, text extraction), while respecting the call limits (3 small calls, 6 python runs per task).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
