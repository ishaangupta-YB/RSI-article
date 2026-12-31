
"""Version 1: solve() writes and runs a Python program for each task, with a direct-answer fallback."""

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
    "Write a complete Python 3 program (standard library only, no file/network access, "
    "no user input) that solves the task below. The program must print exactly one "
    "thing to stdout: the final answer, formatted exactly as requested, with no extra "
    "words, labels, or explanation. Compute the answer in code; do not hardcode a guess "
    "unless the task is trivial to state. Be careful with exact output formatting "
    "(commas, spaces, hex prefixes like 0x, negative signs, capitalization).\n\nTASK:\n"
)


def run_program(code, env):
    out = env.python(code)
    if out.get("stderr") and not (out.get("stdout") or "").strip():
        return None
    text = (out.get("stdout") or "").strip()
    if not text:
        return None
    return text.splitlines()[-1].strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: have the small model write a program, run it, return its output.
    prompt = (
        PROGRAM_PROMPT + task
        + "\n\nReply with the program in one " + FENCE + "python code block and nothing else."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    # Extract the first python code block, or the whole reply if unformatted.
    code = None
    if FENCE + "python" in reply:
        try:
            body = reply.split(FENCE + "python", 1)[1]
            code = body.split(FENCE, 1)[0]
        except IndexError:
            code = None
    if code is None:
        code = reply
    try:
        compile(code, "task.py", "exec")
    except (SyntaxError, ValueError):
        code = None

    if code is not None:
        ans = run_program(code, env)
        if ans is not None:
            return ans
        # One repair attempt: show the error to the small model.
        out = env.python(code)
        err = (out.get("stderr") or "no output; make the program print the answer")[-300:]
        fix = env.small(
            "This Python program was meant to solve a task but failed.\n\nPROGRAM:\n"
            + code + "\n\nERROR/PROBLEM:\n" + err
            + "\n\nReply with the corrected complete program in one " + FENCE
            + "python code block and nothing else.",
            temperature=0.0, max_tokens=400,
        )
        if FENCE + "python" in fix:
            try:
                code2 = fix.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
                if compile(code2, "task.py", "exec"):
                    pass
                ans = run_program(code2, env)
                if ans is not None:
                    return ans
            except (SyntaxError, ValueError):
                pass

    # Strategy 2: ask the small model directly for the final answer.
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=400)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "The current version asks a small model to write a Python program per task, runs it with env.python, and falls back to asking the small model directly. Improve on this (e.g. better prompting, output extraction, retries) but stay within the tool limits: at most 3 env.small calls and 6 env.python calls per task.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
