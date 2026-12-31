
"""Version 1. General solver: asks the small model for a Python program, runs it, falls back to a direct answer."""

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


CODE_PROMPT = (
    "Write a short Python 3 program that solves the task below.\n"
    "The program must read nothing from stdin and must print ONLY the final answer (no explanation, no quotes, no units unless asked).\n"
    "Use only the standard library. Be careful with arithmetic and exact formatting.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with one ```python code block containing the program."
)


ANSWER_PROMPT = (
    "Solve the task below. Think carefully, do the arithmetic step by step, then give the final answer.\n"
    "Reply with ONLY the final answer, nothing else.\n\n"
    "TASK:\n{task}\n\n"
    "FINAL ANSWER:"
)


def _extract_code(reply):
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body
    return reply


def _clean(text):
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
    return text.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: ask the small model for a program and run it.
    code = None
    try:
        reply = env.small(CODE_PROMPT.format(task=task), temperature=0.0, max_tokens=380)
        code = _extract_code(reply)
    except Exception:
        code = None

    if code:
        try:
            compile(code, "prog.py", "exec")
            out = env.python(code)
            stdout = (out.get("stdout") or "").strip()
            stderr = (out.get("stderr") or "").strip()
            if stdout and not stderr:
                return stdout
            if stdout and stderr:
                # program printed something but also errored; still prefer stdout if it looks like an answer
                return stdout
        except Exception:
            pass

    # Attempt 2: ask the small model for the answer directly.
    try:
        reply = env.small(ANSWER_PROMPT.format(task=task), temperature=0.0, max_tokens=300)
        ans = _clean(reply)
        if ans:
            return ans
    except Exception:
        pass

    # Attempt 3: ask for code again with a nudge, run it.
    try:
        nudge = CODE_PROMPT.format(task=task) + "\nMake sure the program prints exactly the expected format."
        reply = env.small(nudge, temperature=0.0, max_tokens=380)
        code2 = _extract_code(reply)
        compile(code2, "prog.py", "exec")
        out = env.python(code2)
        stdout = (out.get("stdout") or "").strip()
        if stdout:
            return stdout
    except Exception:
        pass

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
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
