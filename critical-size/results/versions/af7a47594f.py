
"""Version 1: writes programs to solve tasks instead of guessing."""

FENCE = "`" * 3

SYSTEM = (
    "You write short Python programs. Output ONLY a Python program inside a single "
    "```python code block. The program reads the task from stdin and prints the final "
    "answer to stdout. No explanations, no extra text."
)

PROMPT = """Write a Python program that solves the task below.

Rules:
- Read the task text from stdin (use sys.stdin.read()).
- Print ONLY the final answer to stdout (no labels, no extra text).
- Use only the Python standard library.
- Do the arithmetic in code, never by hand.
- Handle the general case, not just the numbers in this task.

TASK:
{task}
"""


def extract_code(reply):
    """Pull the Python program out of a model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
    elif FENCE in reply:
        body = reply.split(FENCE, 1)[1].split(FENCE, 1)[0]
    else:
        body = reply
    return body.strip() + "\n"


def solve(task, env):
    """Write a program for the task, run it, return its output."""
    code = extract_code(env.small(PROMPT.format(task=task), system=SYSTEM, max_tokens=400))
    try:
        result = env.python(code, stdin=task)
    except Exception:
        result = {}
    out = (result.get("stdout") or "").strip()
    if out:
        return out.splitlines()[-1].strip() if "\n" not in out.strip() else out.strip()
    # Fallback: ask the small model directly.
    return env.small(task + "\n\nReply with only the final answer.", max_tokens=100).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract_code(env.big(prompt))
