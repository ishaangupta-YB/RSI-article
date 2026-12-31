
"""Version 1: Use Python for computation, small model for understanding."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try other fence formats
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
    blocks = []
    for p in parts:
        b = p.split(FENCE, 1)[0]
        blocks.append(b)
    # Also try the whole thing between first and last fence
    if len(parts) > 1:
        blocks.insert(0, (FENCE + "python").join(parts).rsplit(FENCE, 1)[0])
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, try to use Python to compute the answer
    # Ask the small model to write a Python program that solves the task
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer (no explanation, no extra text).\n"
        "The program should use only the Python standard library.\n"
        "Task: " + task + "\n\n"
        "Write just the Python code, no explanation."
    )
    try:
        code_reply = env.small(prompt, temperature=0.0, max_tokens=350)
        # Extract code
        lines = code_reply.strip().split("\n")
        code_lines = []
        in_code = False
        for line in lines:
            if line.strip().startswith("```"):
                if in_code:
                    break
                in_code = True
                continue
            if in_code:
                code_lines.append(line)
        if not code_lines:
            # Maybe no fences, just use the whole reply
            code_lines = lines
        code = "\n".join(code_lines)
        # Run it
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
        if stdout and not stderr:
            return stdout
        elif stdout:
            # There was an error but also some output, try to use it
            # Maybe the error is just a warning
            return stdout
    except Exception:
        pass

    # Fallback: ask the small model directly
    try:
        answer = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=100)
        return answer.strip()
    except Exception:
        return ""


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
