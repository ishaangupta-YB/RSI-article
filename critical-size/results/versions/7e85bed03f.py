
"""Version 2, written by an agent. The agent may rewrite every line of this file, including improve()."""

import re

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


def _clean_code(text):
    """Extract Python code from a reply, tolerating missing/odd fences."""
    m = re.search(FENCE + r"(?:python)?\s*\n(.*?)" + FENCE, text, re.S)
    if m:
        return m.group(1)
    # maybe just raw code
    return text


def _run_python(env, code, stdin=""):
    """Run code in the sandbox. Returns (ok, stdout)."""
    try:
        compile(code, "sol.py", "exec")
    except Exception:
        return False, ""
    try:
        res = env.python(code, stdin=stdin)
    except Exception:
        return False, ""
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if out:
        return True, out
    return False, ""


def _ask_code(env, task, temperature=0.0):
    """Ask the small model for a Python program solving the task."""
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "The program will be run and its stdout is the answer. Use only the standard library.\n"
        "Do not print explanations, only the answer. Be careful with arithmetic, counting, and base conversions.\n"
        "If the task asks for a number, print the number. If it asks for text, print the text.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=temperature, max_tokens=400)
    return _clean_code(reply)


def _ask_direct(env, task):
    """Ask the small model for the answer directly."""
    prompt = (
        "Solve the following task. Reply with ONLY the final answer, nothing else.\n\n"
        "TASK:\n" + task
    )
    return env.small(prompt, temperature=0.0, max_tokens=200).strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: generate code and run it
    code = _ask_code(env, task, temperature=0.0)
    ok, out = _run_python(env, code)
    if ok and out:
        return out

    # Attempt 2: retry code generation with a hint
    code2 = _ask_code(
        env,
        task + "\n\nHint: write clear, simple code. Use built-ins like bin(), int(), sum(), len().",
        temperature=0.4,
    )
    ok, out = _run_python(env, code2)
    if ok and out:
        return out

    # Attempt 3: direct answer from the small model
    ans = _ask_direct(env, task)
    if ans:
        return ans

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
