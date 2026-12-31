
"""Version 2. Improved solve() with better code extraction, retry logic, and verification."""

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
    """Pull a python code block out of a reply, or return the whole thing."""
    if "```python" in reply:
        return reply.split("```python", 1)[1].split("```", 1)[0].strip()
    if "```" in reply:
        return reply.split("```", 1)[1].split("```", 1)[0].strip()
    return reply.strip()


def _run(env, code):
    """Run code, return stdout if clean."""
    try:
        result = env.python(code)
    except Exception:
        return None
    if result.get("stderr"):
        return None
    out = (result.get("stdout") or "").strip()
    return out if out else None


def solve(task, env):
    """
    Solve a task by asking the small model to write a Python script,
    running it, and verifying. Falls back to direct answer.
    """
    # Attempt 1: ask for a script that prints only the answer.
    prompt1 = (
        "Write a short Python program that solves the task below and prints ONLY the final answer.\n"
        "Use only the standard library. Do not print anything else (no labels, no explanation).\n"
        "If the task asks for a specific format (e.g. comma-separated list, reduced fraction), print exactly that.\n\n"
        "TASK:\n" + task + "\n\n"
        "Respond with only a ```python code block."
    )
    reply1 = env.small(prompt1, temperature=0.0)
    code1 = _extract_code(reply1)
    out1 = _run(env, code1)

    # Attempt 2: if the first failed or looks suspicious, ask again with a hint about pitfalls.
    if out1 is None:
        prompt2 = (
            "Write a Python program to solve this task. Print only the final answer.\n"
            "Be careful with: counting items correctly, order of operations, probability (use fractions), "
            "and preserving exact requested formatting.\n\n"
            "TASK:\n" + task + "\n\n"
            "Respond with only a ```python code block."
        )
        reply2 = env.small(prompt2, temperature=0.0)
        code2 = _extract_code(reply2)
        out2 = _run(env, code2)
        if out2 is not None:
            return out2

    if out1 is not None:
        # Verify by asking the model to check the answer against the task.
        verify_prompt = (
            "Task: " + task + "\n"
            "Proposed answer: " + out1 + "\n\n"
            "Does this answer exactly match what the task asks for (format and value)? "
            "Reply with just YES or NO."
        )
        verdict = env.small(verify_prompt, temperature=0.0, max_tokens=10).strip().upper()
        if verdict.startswith("YES"):
            return out1
        # Otherwise, ask directly for the correct answer.
        direct = env.small(
            "Task: " + task + "\n\nReply with only the final answer, in the exact format requested.",
            temperature=0.0,
        ).strip()
        return direct if direct else out1

    # Last resort: direct answer.
    direct = env.small(
        "Task: " + task + "\n\nReply with only the final answer, in the exact format requested.",
        temperature=0.0,
    ).strip()
    return direct


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nGuidance: Common failure modes are (a) the small model writing buggy code (e.g. wrong probability formula, "
        "missing animals in a count), (b) code that crashes, (c) output format not matching what the task asked. "
        "Improve solve() to: extract the code block robustly, run it, verify the output against the task requirements "
        "with a short check, and retry with a stronger prompt if verification fails. "
        "Keep within 3 env.small calls and 6 env.python calls per task.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
