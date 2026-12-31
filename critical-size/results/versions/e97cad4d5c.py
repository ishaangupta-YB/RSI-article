
"""Version 1: solve() delegates computation to small-model-written Python run in env.python."""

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


def _extract_code(reply):
    """Pull Python code out of a small-model reply."""
    parts = reply.split(FENCE + "python")[1:]
    cands = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in cands:
        b = b.strip()
        try:
            compile(b, "task.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return reply.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: have the small model write a Python program that computes the
    # answer, run it, and return what it prints. Python execution is reliable
    # at arithmetic, base conversion, counting, probability, etc., where the
    # small model itself is weak.
    prog_prompt = (
        "Write a short Python 3 program (standard library only) that computes the "
        "answer to the task below and prints exactly the final answer to stdout "
        "with no other text. Print the answer in the exact format the task asks "
        "for (e.g. a reduced fraction as 'a/b', a hex value as '0x...', plain "
        "integers, etc.). Use fractions.Fraction and math.gcd when a reduced "
        "fraction is asked for. Do not use input().\n\nTASK:\n" + task
    )
    code = _extract_code(env.small(prog_prompt, temperature=0.0, max_tokens=400))
    out = env.python(code)
    ans = (out.get("stdout") or "").strip()
    err = out.get("stderr") or ""
    if ans and not err:
        return ans
    # One retry with the error shown, if we have budget.
    retry = _extract_code(env.small(
        prog_prompt + "\n\nYour previous program failed or printed nothing.\n"
        + "STDERR:\n" + err[:300] + "\nWrite a corrected program.",
        temperature=0.0, max_tokens=400))
    out2 = env.python(retry)
    ans2 = (out2.get("stdout") or "").strip()
    if ans2:
        return ans2
    # Last resort: ask the small model directly for the answer.
    return env.small(task + "\n\nReply with only the final answer.",
                     temperature=0.0, max_tokens=400).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep the general strategy: solve() asks the small model to write a Python program that computes the answer, runs it with env.python, and returns its stdout. Fix any bugs you see and improve robustness (prompting, code extraction, retries, answer formatting, fallbacks). Do not exceed 3 env.small calls or 6 env.python calls per task.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
