
"""Version 2: solve() has the small model write a Python program that computes
the answer, runs it, retries with error feedback, and only then falls back to
answering directly. Prompts stress exact formatting (case, punctuation, units)."""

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


def _blocks(reply):
    parts = reply.split(FENCE + "python")[1:]
    blocks = []
    for p in parts:
        b = p.split(FENCE, 1)[0]
        if b.strip(): blocks.append(b)
    if not blocks and reply.strip():
        blocks = [reply]
    return blocks


def _clean(text):
    """Trim a raw answer to a short final-answer string."""
    text = text.strip()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines: return ""
    ans = lines[-1]
    # Drop a trailing ".0" on integral floats (common artifact).
    if ans.endswith(".0"):
        try:
            ans = str(int(float(ans)))
        except ValueError:
            pass
    return ans


def _run(blocks, env):
    """Try running each block; return the first non-empty stdout."""
    for b in blocks:
        try:
            out = env.python(b)
        except Exception:
            continue
        stdout = (out.get("stdout") or "").strip()
        if stdout:
            return _clean(stdout), None
        err = (out.get("stderr") or "").strip()
        if err:
            return None, err.splitlines()[-1]
    return None, None


CODE_RULES = (
    "Rules for the program:\n"
    "- Standard library only, self-contained, no input().\n"
    "- It must print ONLY the final answer with print(), no labels, no explanation.\n"
    "- When the answer is text, preserve the exact capitalization, spacing and "
    "punctuation of the original (do not lowercase or reorder words unless asked).\n"
    "- If the answer is a number, print it as an integer when it is one (no .0, no units).\n"
    "- If the task involves a cipher, try every shift/key programmatically if the "
    "correct one is not stated, and print the decryption that yields readable English.\n"
    "- Double-check the arithmetic: re-read what quantity is asked for (e.g. "
    "unoccupied vs occupied) before printing."
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code_prompt = (
        "Write a self-contained Python 3 program that computes the answer to the "
        "task below and prints ONLY the final answer.\n\n"
        + CODE_RULES + "\n\nTASK:\n" + task +
        "\n\nReply with the program in one ```python code block."
    )
    reply = env.small(code_prompt, max_tokens=400)
    ans, err = _run(_blocks(reply), env)
    if ans is not None:
        return ans
    # Attempt 2: regenerate the program, including any error message.
    retry_prompt = (
        "Your previous program for this task failed or printed nothing useful.\n" +
        (("Error:\n" + err + "\n") if err else "") +
        "Write a new, simpler, correct self-contained Python 3 program.\n\n"
        + CODE_RULES + "\n\nTASK:\n" + task +
        "\n\nReply with the program in one ```python code block."
    )
    reply2 = env.small(retry_prompt, max_tokens=400)
    ans, err2 = _run(_blocks(reply2), env)
    if ans is not None:
        return ans
    # Attempt 3: ask the small model directly for the answer.
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        max_tokens=400,
    )
    return _clean(direct)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The small model is weak at arithmetic and spelling but decent at writing short Python programs, so solve() should usually have it write a program that computes the answer, run that with env.python, and only fall back to answering directly.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
