
"""Version 2: Better prompting, explicit input extraction, code for computation."""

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


def try_python_answer(task, env):
    """Try to solve via generating and running Python code."""
    prompt = (
        "Write a Python program that solves this task and prints the answer.\n"
        "Print ONLY the final answer, nothing else. No prompts, no input().\n"
        "Hard-code any input values directly in the code.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with just the Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0]
            result = env.python(code)
            out = result.get("stdout", "").strip()
            if out:
                lines = [l for l in out.splitlines() if l.strip()]
                if lines:
                    return lines[-1].strip()
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Try Python-based solution for computational tasks
    py_answer = try_python_answer(task, env)
    if py_answer and len(py_answer) < 500:
        return py_answer
    
    # Strategy 2: Direct answer with clear instructions
    prompt = (
        "Answer the following task. Focus on the ACTUAL input, not any examples given.\n"
        "Think step by step, then give ONLY the final answer on the last line.\n"
        "The last line should contain just the answer, no explanation.\n\n"
        "TASK:\n" + task
    )
    reply = env.small(prompt, max_tokens=350)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
