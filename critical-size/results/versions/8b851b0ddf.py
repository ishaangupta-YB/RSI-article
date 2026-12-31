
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


def _extract_code(reply):
    """Pull a python code block out of a model reply, or None."""
    if not reply:
        return None
    m = re.search(FENCE + r"(?:python)?\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    # maybe the reply is bare code
    if "def " in reply or "print(" in reply or "import " in reply:
        return reply
    return None


def _run_code(code, stdin=""):
    """Run code in a subprocess-like sandbox using env.python if available."""
    return None


def _ask_for_program(task, env, extra=""):
    """Ask the small model for a Python program that solves the task."""
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "The program will be run and its stdout is the answer. Use only the standard library.\n"
        "Do not print explanations, only the answer. Be careful with arithmetic and base conversions.\n"
        "Read the task carefully: watch for wording like 'the amount of time he did X and Y combined' "
        "which means multiply by the sum, not add. Watch for 'number of 1 bits' meaning popcount.\n"
        "For fractions, output a reduced fraction like 1/60, not a decimal.\n"
        "For base conversions, use lowercase letters for digits above 9.\n"
        + extra + "\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    return _extract_code(reply)


def _ask_direct(task, env):
    """Ask the small model directly for the answer."""
    prompt = (
        "Solve this task. Reply with ONLY the final answer, no explanation, no units unless asked.\n"
        "If it is a fraction, give a reduced fraction like 1/60. If it is a base conversion, "
        "use lowercase letters for digits above 9.\n\n"
        "TASK:\n" + task
    )
    return env.small(prompt, temperature=0.0, max_tokens=400).strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Try 1: ask for a program and run it
    code = _ask_for_program(task, env)
    if code is not None:
        try:
            compile(code, "sol.py", "exec")
        except Exception:
            code = None
    if code is not None:
        res = env.python(code)
        out = (res.get("stdout") or "").strip()
        if out:
            return out

    # Try 2: ask for a program again with a hint about common pitfalls
    hint = (
        "Common pitfalls to avoid:\n"
        "- 'X the amount of time he did A and B combined' means X * (A + B).\n"
        "- 'number of 1 bits in binary' means bin(n).count('1').\n"
        "- Dice probability: compute favorable / total as a Fraction and reduce.\n"
        "- Base conversion: int(s, base) then convert to target base with lowercase letters.\n"
        "- Read the task literally; do not assume it is a simple sum.\n"
    )
    code = _ask_for_program(task, env, extra=hint)
    if code is not None:
        try:
            compile(code, "sol.py", "exec")
        except Exception:
            code = None
    if code is not None:
        res = env.python(code)
        out = (res.get("stdout") or "").strip()
        if out:
            return out

    # Try 3: ask directly
    return _ask_direct(task, env)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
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
    reply = env.big(prompt)
    try:
        return extract(reply)
    except Exception:
        return source
