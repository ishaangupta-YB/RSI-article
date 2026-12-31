
"""Version 2. More robust solve(): better prompting, code extraction, retries with error feedback, and fallbacks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code(reply):
    """Pull Python code out of a small-model reply."""
    # Prefer fenced blocks.
    if "```" in reply:
        for chunk in reply.split("```"):
            if not chunk:
                continue
            body = chunk
            if body.lower().startswith("python"):
                body = body[6:]
            body = body.strip()
            if body:
                return body
    return reply.strip()


SOLVE_PROMPT = (
    "You are a careful programmer. Write a complete Python 3 program (standard library "
    "only) that computes the answer to the task below and prints it.\n\n"
    "Rules:\n"
    "- The program must print exactly one line: the final answer, formatted exactly as "
    "the task requests (same wording, order, punctuation, case, units).\n"
    "- Do all reasoning/computation in code, not in your head. Never hard-code a guess.\n"
    "- For probabilities use fractions.Fraction and reduce them; if the task wants a "
    "decimal, print the exact decimal.\n"
    "- For word/counting tasks, encode the given data as Python lists/strings and "
    "compute with them.\n"
    "- No input(), no files, no randomness.\n\n"
    "Task: {task}\n\n"
    "Reply with ONLY the code in a ```python block."
)


def solve(task, env):
    """Compute the answer by having the small model write a program, then running it."""
    code = None
    last_err = ""
    for attempt in range(2):
        if attempt == 0:
            prompt = SOLVE_PROMPT.format(task=task)
        else:
            prompt = (
                "Your previous program for this task was wrong or crashed.\n"
                "Error/output was:\n{err}\n\nWrite a corrected, simpler, complete "
                "Python 3 program that prints exactly the final answer line.\n\n"
                "Task: {task}\n\nReply with ONLY the code in a ```python block."
            ).format(err=last_err[:400], task=task)
        reply = env.small(prompt, temperature=0.0)
        code = _extract_code(reply)
        try:
            result = env.python(code)
        except Exception as e:
            last_err = str(e)
            continue
        err = (result.get("stderr") or "").strip()
        out = (result.get("stdout") or "").strip()
        if out and not err:
            return out
        last_err = err or ("empty stdout" if not out else out[:200])

    # Fallback 1: run a tiny harness that just prints a value the model computes inline.
    try:
        reply = env.small(
            "Answer this task. Show brief work, then on the LAST line write "
            "'ANSWER: <final answer>'.\nTask: " + task,
            temperature=0.0,
        )
        for line in reply.strip().splitlines():
            if line.strip().upper().startswith("ANSWER:"):
                return line.split(":", 1)[1].strip()
        return reply.strip().splitlines()[-1].strip()
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n"
        + source
        + "\n\nYOUR SCORE: "
        + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nImprove solve()'s prompting and robustness: make the small model write "
        "code that prints exactly the requested answer format, handle retries with the "
        "error text, and keep fallbacks. Respect the limits (3 env.small, 6 env.python "
        "calls).\n\n"
        + "Reply with the complete new file in one "
        + FENCE
        + "python code block."
    )
    return extract(env.big(prompt))
