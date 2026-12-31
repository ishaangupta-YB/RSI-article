
"""Version 2: solve() writes and runs a Python program; verifies output looks like an answer and retries."""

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


def _code_prompt(task, extra=""):
    return (
        "Write a short Python 3 program that computes the answer to the task below and prints ONLY the answer "
        "(no explanation, no extra text) to stdout. Use the standard library only. Use exact integer arithmetic "
        "where possible (e.g. fractions.Fraction, math.comb) rather than floating point. If the task gives a "
        "specific input, hardcode it in the program. Read the task very carefully: pay attention to who is "
        "being asked about (e.g. 'Linda's brother has N sisters' includes Linda herself), to units requested, "
        "to whether the answer should be a fraction, hex value, integer, etc. Re-read the task once before "
        "writing code.\n\n"
        "TASK:\n" + task + "\n\n"
        + extra +
        "Reply with only one " + FENCE + "python code block containing the program."
    )


def _extract_code(reply):
    try:
        blocks = reply.split(FENCE + "python")[1:]
        if not blocks:
            blocks = reply.split(FENCE)[1:]
        if not blocks:
            return None
        code = blocks[0].split(FENCE, 1)[0]
        compile(code, "prog.py", "exec")
        return code
    except Exception:
        return None


def _run_code(reply, env):
    """Extract a python program from a reply and run it; return its stdout or None."""
    code = _extract_code(reply)
    if code is None:
        return None
    try:
        out = env.python(code, "")
    except Exception:
        return None
    text = (out.get("stdout") or "").strip()
    if not text:
        return None
    return text


def _looks_like_answer(task, ans):
    """Heuristic: reject obviously wrong-looking answers."""
    if ans is None:
        return False
    a = ans.strip()
    if not a:
        return False
    # Reject multi-line dumps unless task asks for it.
    if "\n" in a and "line" not in task.lower():
        return False
    # If task asks for a fraction, answer should contain '/'.
    tl = task.lower()
    if ("fraction" in tl or "reduced fraction" in tl) and "/" not in a:
        # allow "0" or "1" as edge cases
        if a not in ("0", "1"):
            return False
    # If task asks for hex, answer should look hex-ish.
    if ("hex" in tl or "0x" in tl) and not (a.startswith("0x") or a.startswith("-0x") or a.startswith("0X")):
        return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: ask the small model for a program, run it.
    reply = env.small(_code_prompt(task), temperature=0.0, max_tokens=400)
    ans = _run_code(reply, env)
    if _looks_like_answer(task, ans):
        return ans

    # Attempt 2: retry with a nudge about printing only the answer.
    reply = env.small(
        _code_prompt(task, "Make sure the program prints exactly one line: the final answer. "
                           "Double-check your reading of the problem before coding.\n"),
        temperature=0.0, max_tokens=400,
    )
    ans2 = _run_code(reply, env)
    if _looks_like_answer(task, ans2):
        return ans2

    # Attempt 3: fall back to asking for the answer directly.
    direct = env.small(
        task + "\n\nThink step by step, then reply with only the final answer on the last line.",
        temperature=0.0, max_tokens=300,
    ).strip()
    # take last non-empty line
    lines = [l.strip() for l in direct.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return direct


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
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
