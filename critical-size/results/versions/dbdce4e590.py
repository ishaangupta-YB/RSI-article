
"""Version 2, written by an agent. The agent may rewrite every line of this file, including improve()."""

import re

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


def _extract_code(reply):
    m = re.search(FENCE + r"python\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    m = re.search(FENCE + r"\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    return reply


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "The program will be run and its stdout is the answer. Use only the standard library.\n"
        "Read the task VERY carefully. Pay attention to:\n"
        "- The exact output format requested (comma-separated? one word? fraction? number?).\n"
        "- Whether the answer should be a fraction (use fractions.Fraction, print numerator/denominator).\n"
        "- Base conversions: parse the source number in its source base, print in target base (lowercase letters for >9).\n"
        "- Reversing/sorting/transforming lists: actually perform the operation.\n"
        "- Family relations: if X is married to Y, then X is Y's husband/wife depending on gender cues in the names.\n"
        "- Probability: count outcomes exactly (use itertools.product over dice), reduce the fraction.\n"
        "Do not print explanations, only the answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    try:
        compile(code, "sol.py", "exec")
    except Exception:
        code = None
    if code is not None:
        res = env.python(code)
        out = (res.get("stdout") or "").strip()
        if out:
            return out
    # Fallback: ask small model directly for the answer
    reply2 = env.small(
        task + "\n\nThink carefully, then reply with ONLY the final answer, no explanation.",
        temperature=0.0,
        max_tokens=400,
    )
    return reply2.strip()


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
