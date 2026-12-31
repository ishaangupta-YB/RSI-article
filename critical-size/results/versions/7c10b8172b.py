
"""Version 2: aggressive tool use, format preservation, better extraction."""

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


def _run_code(code, env):
    """Run a code block, return cleaned stdout or None."""
    try:
        result = env.python(code)
        stdout = (result.get("stdout") or "").strip()
        if stdout:
            lines = [l.strip() for l in stdout.splitlines() if l.strip()]
            if lines:
                return lines[-1]
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Call 1: ask for a Python program, strongly prefer code for anything non-trivial.
    prompt = (
        "You are solving a task. Here is the task:\n\n" + task + "\n\n"
        "IMPORTANT: Unless this is trivially answerable from your own knowledge in a few words, "
        "write a Python program to solve it. This includes: ciphers, arithmetic, counting, "
        "conversions, hex, list/string manipulation, logic puzzles you can enumerate.\n\n"
        "Preserve the exact output format the task asks for (e.g. keep '0x' prefix for hex, "
        "all-caps if the input is all-caps, etc.).\n\n"
        "Print ONLY the final answer, nothing else.\n\n"
        "Reply with a ```python code block containing a complete program that prints the answer."
    )
    reply = env.small(prompt, max_tokens=400)

    # Try running any code block
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        code = parts[0].split(FENCE, 1)[0] if parts else ""
        if code.strip():
            ans = _run_code(code, env)
            if ans:
                return ans

    # Call 2: ask again, more explicitly for code
    prompt2 = (
        "Task:\n" + task + "\n\n"
        "Write a Python program that computes and prints the final answer. "
        "Match the requested output format exactly. Print only the answer.\n\n"
        "```python"
    )
    reply2 = env.small(prompt2, max_tokens=400)
    if FENCE + "python" not in reply2:
        reply2 = FENCE + "python" + "\n" + reply2
    parts = reply2.split(FENCE + "python")[1:]
    code = parts[0].split(FENCE, 1)[0] if parts else ""
    if code.strip():
        ans = _run_code(code, env)
        if ans:
            return ans

    # Call 3: direct answer fallback
    direct = env.small(task + "\n\nReply with only the final answer, nothing else.", max_tokens=200)
    lines = [l.strip() for l in direct.splitlines() if l.strip()]
    return lines[-1] if lines else direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
        for r in wrong
    )
    history = report.get("history", [])
    hist_str = "\n".join(
        f"Attempt {i}: score={h.get('score','?')}, accepted={h.get('accepted',False)}"
        for i, h in enumerate(history)
    ) if history else "None"
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nHISTORY:\n" + hist_str
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the failure patterns and improve the general approach. "
        "Consider: better prompting, when to use env.python for computation, "
        "how to extract answers reliably, handling edge cases in instructions.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt, temperature=0.7))
