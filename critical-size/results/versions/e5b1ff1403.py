
"""Version 1. Solve by writing and running a Python program with the small model."""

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
    """Pull a python code block out of a reply, tolerating missing fences."""
    if FENCE in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) > 1:
            body = parts[1].split(FENCE, 1)[0]
            return body
        # maybe plain ``` block
        parts = reply.split(FENCE)
        if len(parts) > 1:
            return parts[1]
    return reply


PROMPT = """Write a short Python 3 program that solves the task below and prints ONLY the answer to stdout.

Rules:
- Read the task carefully. Do all parsing and arithmetic in Python; never compute by hand.
- Print exactly the requested format (e.g. lowercase hex with 0x prefix if asked, plain integer otherwise), no extra text.
- Use only the standard library. No input() needed; hardcode the data from the task.
- End with the print(...) statement.

TASK:
{task}

Python program:"""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code = extract_code(env.small(PROMPT.format(task=task), temperature=0.0, max_tokens=400))
    try:
        out = env.python(code)
        ans = (out.get("stdout") or "").strip()
        if ans:
            return ans.splitlines()[-1].strip()
    except Exception:
        pass
    # fallback: ask directly
    reply = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=200)
    return reply.strip().splitlines()[-1].strip() if reply.strip() else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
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
