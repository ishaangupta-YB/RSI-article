
"""Version 1. Improved solve() with a Python-based verification loop and improved improve() logic."""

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
    """Answer one task. Uses Python to verify reasoning and handle arithmetic/logic."""
    
    # Strategy: 
    # 1. Ask the small model to generate a Python script that solves the problem.
    # 2. Run the script.
    # 3. If it fails or errors, try to fix it.
    # 4. If it succeeds, return the stdout.
    
    prompt_code = (
        f"Solve the following task by writing a Python script. "
        f"The script should print ONLY the final answer to stdout.\n\n"
        f"TASK: {task}\n\n"
        f"Write the code inside a ```python block."
    )
    
    # Attempt 1: Generate and Run
    reply = env.small(prompt_code)
    try:
        # Try to extract code from the small model's response
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0].strip()
        else:
            code = reply.strip()
            
        res = env.python(code)
        if not res["stderr"] and res["stdout"].strip():
            return res["stdout"].strip()
    except Exception:
        pass

    # Attempt 2: If Attempt 1 failed, use a more structured prompt to force a Python script
    # We use the small model's ability to write short programs.
    prompt_fix = (
        f"The user wants to solve: {task}\n"
        f"Write a Python script that calculates the answer and prints it. "
        f"Do not include any other text, just the code block.\n"
        f"Example: if the task is 2+2, write `print(4)`"
    )
    
    reply = env.small(prompt_fix)
    try:
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0].strip()
        else:
            code = reply.strip()
        res = env.python(code)
        if not res["stderr"] and res["stdout"].strip():
            return res["stdout"].strip()
    except Exception:
        pass

    # Attempt 3: Final fallback - just ask for the answer directly
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Analyze failures
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "The goal is to maximize the score of solve(task, env).\n\n"
        "CONSTRAINTS:\n"
        "- solve() must use env.small (max 3 calls, 400 tokens each).\n"
        "- solve() can use env.python (max 6 runs, 4 seconds each).\n"
        "- env.small is weak at math/logic but okay at writing code.\n"
        "- env.python is perfect at math/logic/parsing.\n\n"
        "CURRENT STRATEGY:\n"
        "The current solve() tries to prompt the small model to write Python code to solve the task.\n\n"
        "REPORTS:\n"
        f"Score: {report['score']}\n"
        f"Failures:\n{cases}\n\n"
        "INSTRUCTIONS:\n"
        "1. Improve the way solve() uses env.python. Since env.small is bad at math, "
        "the best way to solve tasks is to force env.small to write a Python script that "
        "performs the logic/arithmetic/parsing needed, then run it via env.python.\n"
        "2. Handle edge cases like hex output, base conversion, or logic puzzles by "
        "instructing the model to use specific Python functions (e.g., hex(), int(x, base)).\n"
        "3. Ensure the code extraction logic is robust.\n"
        "4. If the task is a word problem, the Python script should model the entities.\n\n"
        "Return the complete new file in one ```python code block.\n\n"
        "YOUR CURRENT FILE:\n" + source
    )
    
    return extract(env.big(prompt))
