
"""Version 2. Improved solve() with better extraction, verification, and fallback strategies."""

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
    """Extract python code from a reply, handling various markdown formats."""
    if not reply:
        return ""
    # Try ```python ... ```
    if "```python" in reply:
        return reply.split("```python", 1)[1].split("```", 1)[0].strip()
    # Try ``` ... ```
    if "```" in reply:
        parts = reply.split("```")
        if len(parts) >= 3:
            return parts[1].strip()
    return reply.strip()


def _run_code(env, code, stdin=""):
    """Run code safely and return stdout or None on failure."""
    if not code or not code.strip():
        return None
    try:
        result = env.python(code, stdin=stdin)
        if result.get("stderr"):
            return None
        out = result.get("stdout", "")
        return out.strip() if out is not None else None
    except Exception:
        return None


def solve(task, env):
    """
    Solve a task using a Python-based reasoning loop.
    Strategy:
      1. Ask small model to write a Python script that computes the answer and prints it.
      2. Execute the script and return its output.
      3. If that fails, ask small model to write a script that prints the answer directly (no explanation).
      4. If that fails, ask small model for the answer directly.
    """
    # Attempt 1: script-based solution
    prompt1 = (
        "You are a careful problem solver. Write a Python 3 program (standard library only) "
        "that solves the task below and prints ONLY the final answer to stdout, with no other text.\n\n"
        "Important:\n"
        "- Read the task carefully and handle edge cases.\n"
        "- The program must print exactly the answer string (no labels, no quotes unless part of the answer).\n"
        "- Do not print explanations.\n\n"
        f"TASK:\n{task}\n\n"
        "Return only a Python code block."
    )
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
    code1 = _extract_code(reply1)
    out1 = _run_code(env, code1)
    if out1:
        return out1

    # Attempt 2: shorter, more direct script request
    prompt2 = (
        "Write a Python program that computes the answer to this task and prints it. "
        "Print only the answer, nothing else. Standard library only.\n\n"
        f"TASK:\n{task}\n\n"
        "Code:"
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = _extract_code(reply2)
    out2 = _run_code(env, code2)
    if out2:
        return out2

    # Attempt 3: ask directly for the answer
    prompt3 = (
        "Solve the task below. Think step by step, then give ONLY the final answer on the last line, "
        "with no extra text or labels.\n\n"
        f"TASK:\n{task}\n\n"
        "FINAL ANSWER:"
    )
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=400)
    if reply3:
        lines = [ln.strip() for ln in reply3.strip().splitlines() if ln.strip()]
        if lines:
            return lines[-1]
        return reply3.strip()

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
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
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nGuidance:\n"
        "- The small model is unreliable at arithmetic and reasoning but decent at writing short Python programs.\n"
        "- Prefer having the small model write and execute Python to compute the answer.\n"
        "- Handle extraction of code from markdown robustly.\n"
        "- Validate execution output (non-empty, no stderr).\n"
        "- Use multiple attempts with different prompts before falling back to a direct answer.\n"
        "- Keep within the tool limits (<=3 small calls per task, <=6 python runs per task).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
