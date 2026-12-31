
"""Version 1. Improved solve() to use Python as a reasoning engine for complex tasks."""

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
    """
    Answer one task. 
    Uses a multi-step approach:
    1. Attempt to write a Python script to solve the problem (handles math, logic, and conversions).
    2. If the script fails or produces no output, fallback to direct small model response.
    """
    # Strategy: Use the small model to write a Python script that solves the task.
    # This is more robust for math and logic than asking for a direct answer.
    prompt = (
        f"Solve the following task by writing a Python script. "
        f"The script should print the final answer as its only output. "
        f"The task: {task}\n\n"
        "Write only the Python code, no explanation, inside a code block."
    )
    
    # Attempt 1: Generate and run code
    try:
        response = env.small(prompt, temperature=0.0)
        # Try to extract code from the small model's response
        code_match = ""
        if "```python" in response:
            code_match = response.split("```python")[1].split("```")[0].strip()
        elif "```" in response:
            code_match = response.split("```")[1].split("```")[0].strip()
        else:
            code_match = response.strip()
            
        if code_match:
            res = env.python(code_match)
            if res["stderr"] == "" and res["stdout"].strip():
                return res["stdout"].strip()
    except Exception:
        pass

    # Fallback: Direct question to small model
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the 'solve' function to be more robust. Current strategy: try writing a Python script first. "
        "If that fails, try again with a different prompt or fallback. "
        "Consider how to handle cases where the small model doesn't use code blocks correctly.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
