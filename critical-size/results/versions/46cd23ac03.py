
"""Version 2. Improved solve() to reliably generate and execute Python code for math, counting, string manipulation, and logic tasks."""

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
    """Extract Python code from a model reply."""
    if "```python" in reply:
        return reply.split("```python")[1].split("```")[0].strip()
    if "```" in reply:
        return reply.split("```")[1].split("```")[0].strip()
    return reply.strip()


def solve(task, env):
    """
    Answer one task by asking the small model to write a Python script,
    then executing it with env.python. Falls back to direct answers if needed.
    """
    # Prompt engineering: be explicit about the requirements.
    prompt = (
        "You are a precise Python programmer. Write a complete Python script that solves the task below.\n"
        "The script MUST compute the answer and print ONLY the final answer (no quotes, no extra text, no explanation).\n"
        "Use only the Python standard library. Do not use input(). Hardcode any data from the task.\n"
        "Be careful with: counting (legs, items), arithmetic, base conversions, string manipulation, Caesar ciphers, "
        "bit operations, and probability. For Caesar ciphers, try all 26 shifts and pick the one that produces readable English.\n"
        "For 'minimum swaps to alternate' problems, count mismatches against both alternating patterns and take the minimum.\n"
        "For hex/bit problems, use Python's integer arithmetic and format with hex().\n\n"
        f"TASK:\n{task}\n\n"
        "Reply with a single ```python code block containing the script."
    )

    script_reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(script_reply)

    for attempt in range(2):
        try:
            result = env.python(code)
            if result.get("stderr"):
                # Try to fix by asking for a cleaner script
                fix_prompt = (
                    "The following Python code produced an error. Rewrite it to fix the error and print ONLY the final answer.\n"
                    f"TASK:\n{task}\n\nCODE:\n{code}\n\nERROR:\n{result['stderr']}\n\n"
                    "Reply with a single ```python code block."
                )
                code = _extract_code(env.small(fix_prompt, temperature=0.0, max_tokens=400))
                continue
            out = (result.get("stdout") or "").strip()
            if out:
                # Return the last non-empty line (in case of extra prints)
                lines = [l.strip() for l in out.splitlines() if l.strip()]
                if lines:
                    return lines[-1]
        except Exception:
            break

    # Fallback: ask the small model directly
    try:
        direct = env.small(
            f"Solve this task and reply with ONLY the final answer, nothing else:\n\n{task}",
            temperature=0.0, max_tokens=200
        )
        return direct.strip().splitlines()[-1].strip() if direct.strip() else ""
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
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
        + "\n\nKey insight: the small model writes good short Python programs but is bad at arithmetic, counting, and spelling. "
        "solve() must ask env.small to WRITE CODE that computes the answer, run it with env.python, and return the printed output. "
        "Improve prompt wording to cover counting (legs, items), Caesar ciphers (try all shifts), bit/hex operations, "
        "alternating-string swap problems, and multi-step word problems. Add retries and a direct-answer fallback.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
