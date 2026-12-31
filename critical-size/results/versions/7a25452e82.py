
"""Version 2: better prompting, answer extraction, and computation heuristics."""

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


def _first_block(reply):
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            return parts[0].split(FENCE, 1)[0]
    if FENCE in reply:
        parts = reply.split(FENCE)[1:]
        if parts:
            return parts[0].split(FENCE, 1)[0]
    return None


def _last_line(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return lines[-1] if lines else text.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: ask the model to solve it, letting it write code if needed.
    prompt = (
        "You are solving a task. Here is the task:\n\n" + task + "\n\n"
        "Think step by step. If the task requires computation (arithmetic, "
        "string manipulation, base conversion, list operations, decoding, etc.), "
        "write a Python program to solve it and print ONLY the final answer.\n\n"
        "If it's a reasoning/knowledge task that doesn't need computation, "
        "reply with only the final answer.\n\n"
        "IMPORTANT: The final answer must EXACTLY match the format requested in "
        "the task (e.g., '0x...' prefix, comma-separated list, full sentence, "
        "etc.).\n\n"
        "Reply with either just the answer, or a ```python code block containing "
        "a complete program that prints the answer."
    )
    reply = env.small(prompt, max_tokens=400)

    # Check if there's a code block
    code = _first_block(reply)
    if code and code.strip():
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                ans = _last_line(stdout)
                if ans:
                    return ans
        except Exception:
            pass

    # If the reply itself looks like a direct answer (no code), use it
    if not code:
        ans = _last_line(reply)
        if ans:
            # Clean up common prefixes
            for prefix in ("Answer:", "answer:", "The answer is", "Final answer:"):
                if ans.lower().startswith(prefix.lower()):
                    ans = ans[len(prefix):].strip()
            if ans:
                return ans

    # Strategy 2: try a more targeted prompt based on task type
    prompt2 = task + "\n\nReply with ONLY the final answer, exactly as the task requests. No explanation."
    reply2 = env.small(prompt2, temperature=0.3, max_tokens=300)

    code2 = _first_block(reply2)
    if code2 and code2.strip():
        try:
            result = env.python(code2)
            stdout = result.get("stdout", "").strip()
            if stdout:
                ans = _last_line(stdout)
                if ans:
                    return ans
        except Exception:
            pass

    ans = _last_line(reply2)
    for prefix in ("Answer:", "answer:", "The answer is", "Final answer:"):
        if ans.lower().startswith(prefix.lower()):
            ans = ans[len(prefix):].strip()
    return ans if ans else reply2.strip()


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
