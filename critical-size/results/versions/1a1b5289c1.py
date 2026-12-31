
"""Version 3, written by an agent. The agent may rewrite every line of this file, including improve()."""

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


def _extract_code(reply):
    m = re.search(FENCE + r"python\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    m = re.search(FENCE + r"\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    return reply


def _run_program(code, env):
    """Run a Python program, return stripped stdout or None."""
    try:
        compile(code, "sol.py", "exec")
    except Exception:
        return None
    try:
        res = env.python(code)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    return out if out else None


def _clean(ans):
    ans = ans.strip()
    ans = ans.strip('"').strip("'").strip()
    if ans.lower().startswith("answer:"):
        ans = ans.split(":", 1)[1].strip()
    return ans


def _try_code_method(task, env, extra=""):
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "The program will be run and its stdout is the answer. Use only the standard library.\n"
        "Do not print explanations, only the answer. Be careful with arithmetic and base conversions.\n"
        "Read the task carefully: respect the exact output format it asks for (comma-separated list, one word, number, etc.).\n"
        "- For list reversals, reverse the actual list including duplicates, preserving separators.\n"
        "- For counting letters, count case-insensitively only if the task implies it; otherwise count exact occurrences.\n"
        "- For base conversion, write code that parses the source base and formats the target base with digits 0-9a-z.\n"
        "- For relationship questions, answer with a single relationship word.\n"
        + extra +
        "\n\nTASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    out = _run_program(code, env)
    if out:
        return out
    return None


def _try_direct(task, env):
    prompt2 = (
        "Solve the task below. Reply with ONLY the final answer, in exactly the format the task asks for "
        "(e.g. if it asks for a comma-separated list, give that; if one word, give one word; if a number, give the number). "
        "No explanation, no quotes, no extra text.\n\n"
        "TASK:\n" + task
    )
    ans = env.small(prompt2, temperature=0.0, max_tokens=200)
    return _clean(ans)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First try: have the small model write a Python program, run it, use its stdout.
    out = _try_code_method(task, env)
    if out:
        return out

    # Second try: direct answer from small model.
    ans = _try_direct(task, env)
    if ans:
        return ans

    # Third try: one more code attempt with a hint.
    out = _try_code_method(task, env, extra="Be extra careful and double-check the logic before printing.")
    if out:
        return out

    return ans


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
        "Key lessons to encode in solve():\n"
        "- The small model is unreliable at arithmetic, spelling, and counting letters; prefer writing a Python program and running it.\n"
        "- Always extract and honor the exact output format requested by the task (comma-separated list, single word, number, etc.).\n"
        "- For relationship questions, answer with a single relationship word (e.g. 'wife', 'son', 'mother').\n"
        "- For list reversals, reverse the actual list including duplicates, preserving separators.\n"
        "- For counting letters, count case-insensitively only if the task implies it; otherwise count exact occurrences.\n"
        "- For base conversion, write code that parses the source base and formats the target base with digits 0-9a-z.\n"
        "- If the program's stdout is empty or the program errors, fall back to asking the small model directly with strict format instructions.\n"
        "- For probability questions, compute exact fractions/decimals programmatically.\n"
        "- For family relationship questions, reason carefully about siblings (a brother's sisters include all sisters).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
