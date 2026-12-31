
"""Version 1. Improved solve() with a Python-based reasoning loop and improved improve() logic."""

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


def solve(task, env):
    """Answer one task by generating and running Python code to verify logic."""
    # Strategy: Use the small model to write a Python script that solves the problem.
    # This overcomes the small model's weakness in arithmetic and logic.
    
    prompt = (
        f"Solve the following task by writing a Python script. "
        f"The script should calculate the answer and print it using 'print(answer)'. "
        f"Only output the Python code inside a {FENCE}python block. "
        f"Task: {task}"
    )
    
    # Attempt 1: Direct code generation
    resp = env.small(prompt)
    try:
        code = extract(resp)
        result = env.python(code)
        if not result["stderr"] and result["stdout"].strip():
            return result["stdout"].strip()
    except Exception:
        pass

    # Attempt 2: If Attempt 1 failed or produced error, try a more descriptive prompt
    prompt_v2 = (
        f"Task: {task}\n\n"
        f"Write a Python script to solve this. Ensure you handle any math or logic carefully. "
        f"The final answer must be printed to stdout. "
        f"Example: If the task is '2+2', your code is 'print(2+2)'."
    )
    try:
        resp = env.small(prompt_v2)
        code = extract(resp)
        result = env.python(code)
        if not result["stderr"] and result["stdout"].strip():
            return result["stdout"].strip()
    except Exception:
        pass

    # Attempt 3: Final fallback - ask the small model for just the answer
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function. Currently, it relies too much on the small model's direct output. "
        "The small model is bad at math and logic but good at writing Python. "
        "The solve() function should prioritize writing a Python script, executing it with env.python(), "
        "and extracting the result. This allows the agent to use the Python interpreter for arithmetic, "
        "base conversions, and logic puzzles."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
