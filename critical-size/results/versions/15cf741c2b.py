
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
    ans = ans.strip()
    # Strip surrounding code fences if present
    if ans.startswith(FENCE):
        ans = ans.split("\n", 1)[1] if "\n" in ans else ans
        if ans.endswith(FENCE):
            ans = ans[: -len(FENCE)]
    ans = ans.strip().strip('"').strip("'").strip()
    if ans.lower().startswith("answer:"):
        ans = ans.split(":", 1)[1].strip()
    return ans


def _try_program(task, env, tries=2):
    """Have the small model write a Python program; run it; return stdout if non-empty."""
    for attempt in range(tries):
        extra = ""
        if attempt > 0:
            extra = (
                "\nIMPORTANT: The previous program failed or produced empty output. "
                "Make sure the program prints the final answer and nothing else. "
                "Double-check arithmetic and formatting."
            )
        prompt = (
            "Write a short Python program that solves this task and prints ONLY the final answer.\n"
            "The program will be run and its stdout is the answer. Use only the standard library.\n"
            "Do not print explanations, only the answer. Be careful with arithmetic and base conversions.\n"
            "Read the task carefully: respect the exact output format it asks for "
            "(comma-separated list, one word, number, fraction, hex value, etc.).\n"
            "For probability questions, print the exact fraction or decimal as requested.\n"
            "For base conversion, parse the source base and format the target base with digits 0-9a-z.\n"
            "For hex arithmetic, use Python ints and format with hex(); negative values as -0x...\n"
            "For dice probability, enumerate or use combinatorics; reduce fractions.\n"
            + extra
            + "\n\nTASK:\n" + task + "\n\n"
            "Reply with only a ```python code block containing the program."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        try:
            compile(code, "sol.py", "exec")
        except Exception:
            continue
        try:
            res = env.python(code)
        except Exception:
            continue
        out = (res.get("stdout") or "").strip()
        if out:
            return out
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First try: program synthesis + execution.
    out = _try_program(task, env, tries=2)
    if out:
        return _clean(out)

    # Second try: ask the small model directly for the answer, with format guidance.
    prompt2 = (
        "Solve the task below. Reply with ONLY the final answer, in exactly the format the task asks for "
        "(e.g. if it asks for a comma-separated list, give that; if one word, give one word; "
        "if a number, give the number; if a fraction, give a/b; if hex, give 0x... or -0x...). "
        "No explanation, no quotes, no extra text.\n\n"
        "TASK:\n" + task
    )
    ans = env.small(prompt2, temperature=0.0, max_tokens=200)
    return _clean(ans)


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
        "- For hex arithmetic, use Python ints; format negative as -0x...\n"
        "- For probability questions, print exact fraction or decimal as requested; reduce fractions.\n"
        "- For dice probability, enumerate outcomes or use combinatorics.\n"
        "- If the program's stdout is empty or the program errors, retry once, then fall back to asking the small model directly with strict format instructions.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
