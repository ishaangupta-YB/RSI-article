
"""Version 2. More robust code extraction, better prompts, retry with a different
strategy, last-line output handling, and a direct-answer fallback."""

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


def _get_code(reply):
    """Extract a Python snippet from a small-model reply."""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python")[1].split(FENCE)[0].strip()
    if FENCE in reply:
        return reply.split(FENCE)[1].strip()
    # No fences: take the lines that look like code (heuristic: whole reply).
    return reply.strip()


def _run(code, env):
    try:
        return env.python(code)
    except Exception:
        return {"stdout": "", "stderr": "run failed"}


def solve(task, env):
    # Attempt 1: ask for a careful, self-contained program.
    p1 = (
        "Task:\n" + task + "\n\n"
        "Write a Python 3 program (standard library only) that computes the correct "
        "answer to this task and prints it. Guidelines:\n"
        "- Parse any data (numbers, strings, lists) directly out of the task text into the code.\n"
        "- Implement the required logic generally and carefully; double-check edge cases.\n"
        "- If it asks for a number, print just the number. If it asks for text, print just that text.\n"
        "- The program's stdout must be ONLY the final answer, nothing else.\n"
        "Reply with only the code in a " + FENCE + "python block."
    )
    r = _run(_get_code(env.small(p1, temperature=0.0)), env)
    out = r.get("stdout", "").strip()
    if out and not r.get("stderr"):
        return out.splitlines()[-1].strip()

    # Attempt 2: reason step by step first, then code (different strategy).
    p2 = (
        "Task:\n" + task + "\n\n"
        "First briefly state the steps needed to solve this. Then write a complete "
        "Python 3 program that computes the answer and prints ONLY the final answer "
        "(no labels, no units unless asked). Standard library only. Put the code in a "
        + FENCE + "python block."
    )
    r2 = _run(_get_code(env.small(p2, temperature=0.0)), env)
    out2 = r2.get("stdout", "").strip()
    if out2 and not r2.get("stderr"):
        return out2.splitlines()[-1].strip()

    # Attempt 3: direct answer from the small model.
    p3 = task + "\n\nReply with only the final answer, nothing else."
    return env.small(p3, temperature=0.0, max_tokens=200).strip().splitlines()[-1].strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just the listed cases.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\n"
        + "SOME TASKS YOU GOT WRONG (look for patterns: bad logic in generated code, "
          "parsing failures, wrong output format):\n" + cases
        + "\n\nKeep what works (generate-and-run with retries and a direct fallback). "
          "Fix what fails: make the generated-code prompts clearer, make code extraction "
          "more robust, and make sure exactly one clean answer line is returned. "
          "You have at most 3 env.small calls and 6 env.python runs per task in solve().\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
