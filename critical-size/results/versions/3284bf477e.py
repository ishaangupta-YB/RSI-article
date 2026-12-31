
"""Version 1, written by the agent.

solve() asks the small model to write a Python program that computes the
answer, runs it with env.python, retries once on failure, then falls back to
asking the small model directly.  improve() asks the big model to rewrite the
file, showing it the tasks the current version got wrong.
"""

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


PROGRAM_PROMPT = (
    "Write a complete Python 3 program that prints the answer to this task:\n\n"
    "{task}\n\n"
    "Rules:\n"
    "- The program must print exactly one line: the final answer, and nothing else.\n"
    "- Compute the answer in code (do not just hardcode a guess); use only the Python standard library.\n"
    "- Print the answer in the exact format the task asks for (a number, a word, or a comma-separated list if asked).\n"
    "- If the task needs factual knowledge rather than computation, just print that answer directly.\n\n"
    "Reply with only the program inside a {fence}python code block{fence}."
)

_ANSWER_PREFIX = re.compile(r"^(?:the\s+)?(?:final\s+)?answer(?:\s+is)?\s*[:\-]?\s*", re.I)


def get_code(reply):
    """Extract the first code block from a reply (```python, plain ```, or raw)."""
    marker = FENCE + "python"
    if marker in reply:
        after = reply.split(marker, 1)[1]
        if FENCE in after:
            return after.split(FENCE, 1)[0].strip()
    if FENCE in reply:
        after = reply.split(FENCE, 1)[1]
        if FENCE in after:
            return after.split(FENCE, 1)[0].strip()
    if "print" in reply:
        return reply.strip()
    return None


def clean_output(raw):
    """Take the last non-empty line and strip a leading 'Answer:' style prefix."""
    lines = [l.strip() for l in raw.splitlines() if l.strip()]
    if not lines:
        return None
    line = lines[-1]
    m = _ANSWER_PREFIX.match(line)
    if m:
        rest = line[m.end():].strip()
        if rest:
            line = rest
    return line


def run_program(code, env):
    """Run a candidate program. Return a dict with ok/out/err."""
    if not code or "print" not in code:
        return {"ok": False, "out": "", "err": "no runnable program"}
    try:
        result = env.python(code)
    except Exception as exc:
        return {"ok": False, "out": "", "err": str(exc)}
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    if out:
        cleaned = clean_output(out)
        if cleaned:
            return {"ok": True, "out": cleaned, "err": ""}
    return {"ok": False, "out": "", "err": err or "no output"}


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = PROGRAM_PROMPT.format(task=task, fence=FENCE)

    # Attempt 1: have the small model write a program that computes the answer.
    code = get_code(env.small(prompt, temperature=0.0, max_tokens=400))
    result = run_program(code, env)
    if result["ok"]:
        return result["out"]

    # Attempt 2: one retry, mentioning what went wrong if we have a program.
    if code is not None:
        note = ("\n\nYour previous program was:\n" + code
                + "\n\nIt failed with this error:\n" + result["err"][:300]
                + "\n\nWrite a fixed, simpler program.")
    else:
        note = "\n\nReply with ONLY the program inside the code block, nothing else."
    code = get_code(env.small(prompt + note, temperature=0.0, max_tokens=400))
    result = run_program(code, env)
    if result["ok"]:
        return result["out"]

    # Attempt 3: fall back to asking the small model directly for the answer.
    return env.small(task + "\n\nReply with only the final answer.",
                     temperature=0.0, max_tokens=400)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just the listed cases.\n"
        "Keep whatever parts of the current strategy are working; fix what fails.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
