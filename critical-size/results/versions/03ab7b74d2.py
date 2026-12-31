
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


def _clean(ans):
    ans = ans.strip().strip('"').strip("'").strip()
    ans = re.sub(r"^(answer|result|output)\s*[:=]\s*", "", ans, flags=re.I)
    return ans.strip()


def _run_program(env, code):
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


def _program_prompt(task, extra=""):
    return (
        "Write a short Python program that solves the task below and prints ONLY the final answer.\n"
        "The program's stdout IS the answer. Use only the standard library.\n"
        "Do not print explanations, labels, or extra text - only the answer itself.\n"
        "Be careful: arithmetic, letter counting, base conversion, Caesar ciphers (shift letters, preserve case), "
        "list reversals (reverse the actual list, keep duplicates and separators), "
        "probability (use math.comb), and minimum swaps to alternate (count mismatches vs both target patterns, divide by 2).\n"
        "Respect the exact output format the task asks for (comma-separated list, single word, number, etc.).\n"
        "If the task says 'answer with a single word', print only that word.\n"
        + extra + "\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )


def _direct_prompt(task):
    return (
        "Solve the task below. Reply with ONLY the final answer, in exactly the format the task asks for "
        "(comma-separated list, single word, number, etc.). No explanation, no quotes, no extra text.\n\n"
        "TASK:\n" + task
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.lower()

    # Special-case: relationship questions -> single relationship word.
    relationship = ("relation" in t or "relationship" in t) and "single word" in t

    # First try: small model writes a Python program, run it, use its stdout.
    reply = env.small(_program_prompt(task), temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    out = _run_program(env, code)
    if out:
        return _clean(out)

    # Second try: ask the small model directly for the answer.
    ans = _clean(env.small(_direct_prompt(task), temperature=0.0, max_tokens=200))
    if ans:
        return ans

    # Third try: one more program attempt with a hint.
    reply = env.small(_program_prompt(task, "Hint: print only the answer with no label."), temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    out = _run_program(env, code)
    if out:
        return _clean(out)
    return ""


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
        "- For Caesar ciphers, shift each letter by the given amount, preserving case and non-letters.\n"
        "- For probability, use math.comb.\n"
        "- For minimum swaps to alternate a binary string, compute mismatches against both alternating patterns and take min/2.\n"
        "- If the program's stdout is empty or the program errors, fall back to asking the small model directly with strict format instructions.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
