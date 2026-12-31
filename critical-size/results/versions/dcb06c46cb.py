
"""Version 1: Use the small model to write Python code, then execute it."""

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


def extract_code(reply):
    """Extract a code block from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    if not parts: return None
    code = parts[0].split(FENCE, 1)[0]
    return code


def solve(task, env):
    """Answer one task. Try having the small model write Python to solve it."""
    # Strategy 1: Ask small model to write and run Python
    prompt = (
        "Write a Python program that solves this task and prints the answer.\n"
        "The program should print ONLY the final answer, nothing else.\n\n"
        "Task: " + task + "\n\n"
        "Reply with only a Python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        code = extract_code(reply)
        if code:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                # Take the last non-empty line as the answer
                lines = [l.strip() for l in stdout.splitlines() if l.strip()]
                if lines:
                    return lines[-1]
    except Exception:
        pass

    # Strategy 2: Direct answer from small model
    try:
        return env.small(task + "\n\nReply with only the final answer.", max_tokens=350).strip()
    except Exception:
        pass

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"]) + 
        (("\nERROR: " + str(r["error"])) if r.get("error") else "")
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
