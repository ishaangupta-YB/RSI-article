
"""Version 1: solve() writes and runs a Python program to compute answers."""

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


CODE_PROMPT = """Write a short Python 3 program that reads NO input and prints exactly one line: the final answer to the task below.
The program must compute the answer itself (do arithmetic, string operations, simulate the situation, etc.), not just state it.
Print only the answer, with no units, no explanation, no extra text. If the answer is a number, print just the number.
End with a print() of the final answer.

TASK:
{task}"""


def run_code_answer(task, env):
    """Ask the small model for a program, run it, return its printed answer or None."""
    code = env.small(CODE_PROMPT.format(task=task))
    parts = code.split(FENCE)
    blocks = [parts[i] for i in range(len(parts)) if i % 2 == 1]
    if not blocks:
        blocks = [code]
    for b in blocks:
        b = b.strip()
        if not b:
            continue
        try: compile(b, "task.py", "exec")
        except (SyntaxError, ValueError): continue
        out = env.python(b)
        if out and out.get("stdout"):
            lines = [l.strip() for l in out["stdout"].strip().splitlines() if l.strip()]
            if lines:
                return lines[-1]
    return None


def direct_answer(task, env):
    """Ask the small model directly for the answer."""
    reply = env.small(
        task + "\n\nReply with ONLY the final answer, nothing else. "
        "No units, no explanation, no sentence: just the answer itself."
    ).strip()
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    return lines[-1] if lines else reply


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    try:
        ans = run_code_answer(task, env)
        if ans is not None:
            return ans
    except Exception:
        pass
    try:
        return direct_answer(task, env)
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "solve() may call env.small (weak LLM, unreliable at arithmetic/spelling), env.python (runs Python, stdlib only), "
        "and should prefer having the small model WRITE A PYTHON PROGRAM that computes the answer, then run it with env.python. "
        "Keep a direct-answer fallback. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
