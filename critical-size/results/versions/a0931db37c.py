
"""Version 1: solve() has the small model write a Python program, then runs it.
This fixes arithmetic/counting/probability tasks that the weak model fails at."""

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


def strip_fences(text):
    """Remove markdown code fences the small model may add around its program."""
    lines = text.strip().splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    while lines and lines[-1].startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines)


def code_prompt(task):
    return (
        "Write a short self-contained Python 3 program (standard library only) that solves this task:\n\n"
        + task
        + "\n\nThe program must print ONLY the final answer on a single line: no explanation, "
        "no labels like 'Answer:', just the value. Compute the answer with real code, never guess. "
        "Do not read input. Reply with the program in one ```python code block."
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1 and 2: have the small model write a program, then actually run it.
    for temp in (0.0, 0.5):
        raw = env.small(code_prompt(task), temperature=temp, max_tokens=400)
        code = strip_fences(raw)
        try:
            run = env.python(code)
        except Exception:
            continue
        out = (run.get("stdout") or "").strip()
        if out:
            # If it printed several lines, the last non-empty line is most likely the answer.
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            return lines[-1] if lines else out
    # Fallback: answer directly (best effort for non-computational tasks).
    direct = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=400)
    return direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Notes on the environment: env.small is weak at arithmetic, counting and spelling but decent at writing short Python programs; "
        "env.python actually runs a program, so making solve() generate and run code is usually more reliable than answering directly.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
