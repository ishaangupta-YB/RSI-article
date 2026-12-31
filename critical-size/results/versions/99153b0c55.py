
"""Version 1: solve() writes and runs Python programs; improve() asks the big model to rewrite the file."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _clean(text):
    """Pull the answer out of a code reply: prefer the last printed line of a fenced block."""
    if not text:
        return ""
    t = text.strip()
    if FENCE in t:
        parts = t.split(FENCE)
        # take the content of the largest fenced block
        cands = [p for p in parts if "def " not in p and p.strip()]
        if cands:
            t = max(cands, key=len).strip()
            if t.startswith("python"):
                t = t[len("python"):].strip()
    return t.strip()


SOLVE_PROMPT = (
    "You are a careful problem solver. Write a short Python 3 program that computes the answer and prints it with print().\n"
    "The program must read nothing from input; all data is already in the program.\n"
    "Do NOT print anything except the final answer. Do NOT use markdown outside the code block.\n"
    "The answer must be exactly the expected form (a number, a single word, etc.).\n\n"
    "TASK:\n{task}\n\n"
    "Reply with one ```python code block containing the program."
)

FIX_PROMPT = (
    "Your Python program produced the wrong answer.\n\n"
    "TASK:\n{task}\n\n"
    "PROGRAM:\n{code}\n\n"
    "STDOUT:\n{stdout}\nSTDERR:\n{stderr}\n\n"
    "Expected answer: {expected}\n\n"
    "Find the bug in the reasoning or code and reply with a corrected ```python code block."
)


def solve(task, env):
    """Answer one task by writing and running a Python program."""
    code = ""
    stdout = stderr = ""
    last = ""
    for attempt in range(3):
        if attempt == 0:
            prompt = SOLVE_PROMPT.format(task=task)
        else:
            prompt = FIX_PROMPT.format(task=task, code=code, stdout=stdout, stderr=stderr, expected=last)
        reply = env.small(prompt, temperature=0.0, max_tokens=400)
        new_code = _clean(reply)
        if not new_code.strip():
            continue
        code = new_code
        try:
            res = env.python(code)
        except Exception as e:  # env.python should not raise, but be safe
            stderr = str(e)
            continue
        stdout = (res.get("stdout") or "").strip()
        stderr = (res.get("stderr") or "").strip()
        if stdout and not stderr:
            # take the last non-empty line as the answer
            lines = [l.strip() for l in stdout.splitlines() if l.strip()]
            if lines:
                return lines[-1]
        last = stdout or stderr
    # fall back: ask the small model directly
    try:
        return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200).strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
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
