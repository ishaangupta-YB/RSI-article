
"""Version 1: write and run a Python program to compute the answer."""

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
    """Pull a single python program out of a model reply."""
    if FENCE + "python" in reply:
        reply = reply.split(FENCE + "python", 1)[1]
    elif FENCE in reply:
        reply = reply.split(FENCE, 1)[1]
    if FENCE in reply:
        reply = reply.split(FENCE, 1)[0]
    return reply.strip()


PROMPT = """Write a short Python 3 program (standard library only) that computes the answer to this task and prints ONLY the final answer (no units, no extra words).

Rules:
- Do the computation in code; do not do arithmetic in your head.
- Read any numbers from the task text and put them in the code as literals.
- Print exactly the expected format (just the number/string).
- No input() calls, no explanations, just the program.

TASK:
{task}
"""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    reply = env.small(PROMPT.format(task=task), temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    try:
        out = env.python(code)
        ans = (out.get("stdout") or "").strip()
        if ans:
            return ans.splitlines()[-1].strip()
    except Exception:
        pass
    # Fallback: ask for the answer directly.
    reply = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=100)
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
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
