
"""Version 2: use the small model to write a Python program, run it, and verify/repair."""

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


def extract_code(reply):
    """Pull the first python code block (or bare code) out of a model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    return reply


PROMPT = (
    "Write a short Python 3 program (standard library only) that reads the problem below "
    "from standard input and prints ONLY the final answer, with no extra words.\n"
    "The program must compute the answer exactly (use integer arithmetic, fractions, etc.).\n"
    "Do not hardcode the answer; the program must work for any similar input.\n"
    "Reply with only a ```python code block.\n\n"
    "PROBLEM:\n{task}\n"
)

PROMPT2 = (
    "The Python program below was written to solve the problem, but it produced the wrong answer. "
    "Fix the program so it prints the correct answer. Reply with only a ```python code block.\n\n"
    "PROBLEM:\n{task}\n\n"
    "PROGRAM:\n{code}\n\n"
    "IT PRINTED:\n{got}\n\n"
    "THE CORRECT ANSWER IS:\n{expected}\n"
)

PROMPT3 = (
    "Solve the problem below. Think step by step, then give the final answer on its own line, "
    "formatted exactly as requested by the problem.\n\n"
    "PROBLEM:\n{task}\n"
)


def _last_line(text):
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def _run(code, task, env):
    out = env.python(code, stdin=task)
    text = (out.get("stdout") or "").strip()
    return _last_line(text)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code = None
    # Attempt 1: write a program and run it.
    try:
        reply = env.small(PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        ans = _run(code, task, env)
        if ans:
            return ans
    except Exception:
        pass
    # Attempt 2: ask the small model for the answer directly (with reasoning).
    try:
        reply = env.small(PROMPT3.format(task=task), temperature=0.0, max_tokens=400)
        ans = _last_line(reply)
        if ans:
            return ans
    except Exception:
        pass
    # Attempt 3: retry program generation with a different temperature.
    try:
        reply = env.small(PROMPT.format(task=task), temperature=0.3, max_tokens=400)
        code2 = extract_code(reply)
        ans = _run(code2, task, env)
        if ans:
            return ans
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
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
