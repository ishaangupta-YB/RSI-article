
"""Version 1, improved with a Python-based reasoning loop. The agent now attempts to write and execute Python code to solve complex tasks."""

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
    """Answer one task. Uses a multi-step approach: attempt code execution first, then direct answer."""
    
    # Step 1: Try to generate a Python script to solve the task.
    # We ask the small model to think step-by-step and provide a script.
    prompt = (
        f"Task: {task}\n\n"
        "If this task requires math, logic, counting, or complex manipulation, "
        "write a Python script to solve it. The script should print the final answer "
        "as the very last thing in its stdout. "
        "Wrap your code in ```python ... ``` blocks. "
        "If the task is a simple question, just answer it."
    )
    
    response = env.small(prompt, temperature=0.0)
    
    # Step 2: If the response contains a python block, try to run it.
    if "```python" in response:
        try:
            # Extract code from the first python block found
            code_part = response.split("```python")[1].split("```")[0].strip()
            result = env.python(code_part)
            if not result["stderr"] and result["stdout"].strip():
                return result["stdout"].strip()
        except Exception:
            pass # Fallback to direct answer if execution fails

    # Step 3: If no code was provided or it failed, try a direct answer.
    # We try to refine the prompt to be more concise for the small model.
    direct_prompt = f"{task}\n\nProvide only the final answer, no explanation."
    answer = env.small(direct_prompt, temperature=0.0)
    
    # Clean up common artifacts from small models
    answer = answer.strip().strip('\"').strip("'")
    return answer


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy Advice: The agent failed on math, spelling, logic, and counting. "
        "The current version tries to use Python, but it might be too fragile in how it extracts code or handles errors. "
        "Improve the robustness of the Python execution loop and the prompting strategy to ensure the small model "
        "actually produces usable code for complex problems.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
