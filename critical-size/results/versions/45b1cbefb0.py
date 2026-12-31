
"""Version 1: solve() writes and runs Python to compute answers, with fallbacks."""

import re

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


def _code_blocks(reply):
    """Return candidate Python programs from a reply: fenced blocks first, then whole reply."""
    blocks = []
    for m in re.finditer(r"```(?:python)?\s*\n(.*?)```", reply, re.S):
        blocks.append(m.group(1))
    blocks.append(reply)
    return blocks


def _clean(out):
    """Return the last non-empty line of output, trimmed."""
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    return lines[-1] if lines else ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.strip()

    # Cheap deterministic shortcuts for common trick-question formats.
    m = re.search(r"spell this word backward[^:]*:\s*([A-Za-z]+)", t, re.I)
    if m: return m.group(1)[::-1]

    program_hint = (
        "Write a complete Python 3 program that computes the answer to the task "
        "below and prints it with print(). Standard library only. Print ONLY the "
        "final answer (a number, word, or short string), nothing else. Do not "
        "explain. If the task is not really computable with code, print your best "
        "short answer anyway.\n\nTASK:\n" + task
    )

    # Attempt 1: small model writes a program; we run it.
    reply = env.small(program_hint)
    for code in _code_blocks(reply):
        code = code.strip()
        if not code: continue
        try:
            r = env.python(code)
        except Exception:
            continue
        if r.get("stderr", "").strip() == "" and _clean(r.get("stdout", "")):
            return _clean(r["stdout"])

    # Attempt 2: ask the small model to fix the program (reuse its first idea).
    if r is not None and r.get("stderr", "").strip():
        fix = ("This Python program has a bug or printed nothing useful.\n\nPROGRAM:\n"
               + code[:1200] + "\n\nERROR:\n" + r["stderr"][:300]
               + "\n\nTASK:\n" + task
               + "\n\nReply with the corrected complete program in one ```python block. "
               + "It must print only the final answer.")
        reply2 = env.small(fix)
        for code2 in _code_blocks(reply2):
            code2 = code2.strip()
            if not code2: continue
            try:
                r2 = env.python(code2)
            except Exception:
                continue
            if r2.get("stderr", "").strip() == "" and _clean(r2.get("stdout", "")):
                return _clean(r2["stdout"])

    # Attempt 3: direct answer from the small model.
    return env.small(task + "\n\nReply with only the final answer, nothing else.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Constraints solve() must respect: at most 3 env.small calls per task, at most 400 tokens each; "
        "at most 6 env.python runs per task; standard library only. The small model is bad at arithmetic and "
        "spelling but decent at writing short Python programs, so prefer having it write a program that "
        "env.python runs, with careful fallbacks and robust extraction of the final answer.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
