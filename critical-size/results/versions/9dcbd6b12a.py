
"""Version 1. Improved solve() using a Python-based reasoning loop to handle math, logic, and spelling."""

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
    """Answer one task. Uses a Python interpreter to verify reasoning, math, or string manipulations."""
    
    # Strategy: Ask the small model to write a Python script that solves the problem.
    # This leverages the small model's ability to write code and the env.python's ability to execute it.
    
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. The script must print the final answer as its only output. "
        "For math, calculate it. For spelling, manipulate the string. For logic, simulate or calculate. "
        "Provide ONLY the Python code, no explanation."
    )
    
    # Attempt 1: Direct code generation
    code_resp = env.small(prompt, temperature=0.0)
    
    # Try to clean the response in case it includes markdown
    if "```python" in code_resp:
        code_resp = code_resp.split("```python")[1].split("```")[0].strip()
    elif "```" in code_resp:
        code_resp = code_resp.split("```")[1].split("```")[0].strip()

    try:
        res = env.python(code_resp)
        if res["stderr"] == "":
            # If it worked, return stdout (trimmed)
            return res["stdout"].strip()
    except Exception:
        pass

    # Attempt 2: If Attempt 1 failed or produced stderr, try a more structured prompt
    # We ask the model to think step by step inside the code.
    prompt_v2 = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. "
        "Include comments explaining your logic. "
        "The final answer must be printed via print(). "
        "Example for 'bedare' backward: print('bedare'[::-1])\n"
        "Provide ONLY the Python code."
    )
    code_resp = env.small(prompt_v2, temperature=0.0)
    if "```python" in code_resp:
        code_resp = code_resp.split("```python")[1].split("```")[0].strip()
    elif "```" in code_resp:
        code_resp = code_resp.split("```")[1].split("```")[0].strip()

    try:
        res = env.python(code_resp)
        if res["stderr"] == "":
            return res["stdout"].strip()
    except Exception:
        pass

    # Attempt 3: Fallback to direct small model answer if code fails
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
