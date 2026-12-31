
"""Version 1: code-generating solver. The small model writes Python, we run it."""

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


def extract_code(reply):
    """Pull a python code block out of a small-model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body.strip()
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body.strip()
    return reply.strip()


CODE_SYSTEM = (
    "You write short Python programs that compute an exact answer. "
    "The program must read nothing from stdin, must print ONLY the final answer with print(), "
    "and must not use any third-party libraries. Use exact integer arithmetic. "
    "Do not include explanations, only the code."
)

CODE_PROMPT = """Write a Python program that solves the task below and prints ONLY the final answer.

Rules:
- Use only the standard library.
- Print exactly the answer string, nothing else (no labels, no quotes, no extra newlines).
- Do arithmetic exactly with Python integers (never rely on mental math).
- For counting letters, use str.count on the exact text given.
- For base conversion, write a helper function.
- For bit counting, use bin(n).count('1') or bit_length loops.
- For ciphers, brute force or apply the stated shift.
- For word problems, reason carefully in code (e.g. Susan's brother has all of Susan's sisters plus Susan).

TASK:
{task}

Reply with one ```python code block containing the program."""


def run_code(code, env):
    """Execute code and return stdout stripped, or None on failure."""
    try:
        res = env.python(code)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    return out if out else None


def solve(task, env):
    """Answer one task by generating and running code."""
    prompt = CODE_PROMPT.format(task=task)
    attempts = []
    for i in range(3):
        temp = 0.0 if i == 0 else 0.3
        try:
            reply = env.small(prompt, temperature=temp, max_tokens=400, system=CODE_SYSTEM)
        except Exception:
            break
        code = extract_code(reply)
        if not code:
            continue
        attempts.append(code)
        out = run_code(code, env)
        if out is not None and out != "":
            return out
    # Fallback: ask the small model directly for the answer.
    try:
        return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200).strip()
    except Exception:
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
