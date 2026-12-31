
"""Version 2. More robust code generation, retries, and answer formatting."""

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


def get_code(reply):
    """Extract a python code block from a reply, or use the whole reply."""
    if "```python" in reply:
        try:
            return reply.split("```python")[1].split("```")[0].strip()
        except IndexError:
            pass
    if "```" in reply:
        try:
            return reply.split("```")[1].split("```")[0].strip()
        except IndexError:
            pass
    return reply.strip()


def solve(task, env):
    """
    Answer one task: generate a Python script with env.small, run it with
    env.python, retry with feedback if it fails, and fall back to a direct
    answer if coding fails entirely.
    """
    prompt = (
        "Write a short Python program (standard library only) that computes the answer to this task:\n\n"
        + task + "\n\n"
        "Rules:\n"
        "- Compute the answer in code; do not just print a guessed value.\n"
        "- Print exactly one line: the final answer, formatted exactly as the task requires "
        "(include prefixes like 0x for hex, use reduced fractions like 3/4 for probabilities if asked, no units unless asked).\n"
        "- Print nothing else.\n"
        "- Use exact arithmetic (fractions.Fraction, integers) rather than floats when possible.\n"
        "Reply with only the code in a ```python block."
    )

    code = get_code(env.small(prompt, temperature=0.0, max_tokens=400))

    for attempt in range(2):
        try:
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            err = (result.get("stderr") or "").strip()
            if out and not err:
                return out
            if out and err:
                return out  # tolerate warnings
            # Empty output: retry with feedback
            fb = "Your program printed nothing. It must print the final answer. Task:\n" + task
            if err:
                fb += "\nIt raised this error:\n" + err[-300:]
            fb += "\nRewrite the program. Reply with only the code in a ```python block."
            code = get_code(env.small(fb, temperature=0.0, max_tokens=400))
        except Exception:
            code = get_code(env.small(
                "Task:\n" + task +
                "\n\nWrite a Python program that prints the answer. Only code, in a ```python block.",
                temperature=0.0, max_tokens=400))

    # Last resort: run whatever we last got, then direct answer.
    try:
        result = env.python(code)
        out = (result.get("stdout") or "").strip()
        if out:
            return out
    except Exception:
        pass

    return env.small(
        task + "\n\nReply with only the final answer, formatted exactly as the task requests.",
        temperature=0.0, max_tokens=400).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy hints: make solve() robust at extracting and running generated code, retry with error feedback, "
        "insist on exact answer formatting (0x prefixes for hex, reduced fractions for probabilities, no units unless asked), "
        "and prefer exact arithmetic. Consider up to 3 env.small calls and up to 6 env.python runs per task.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
