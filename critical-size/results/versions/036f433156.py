
"""Version 1. Improved solve() using a code-execution loop to handle reasoning, math, and spelling tasks."""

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
    Answer one task. Uses a multi-step approach:
    1. Attempt direct answer.
    2. If failed or complex, attempt to write a Python script to solve the problem.
    3. Use Python to verify math, spelling, or logic.
    """
    
    # Strategy 1: Try to solve it directly with a single call first (for very simple tasks)
    # But given the failures, we should immediately lean towards a "Think -> Code -> Answer" loop.
    
    prompt_plan = (
        f"Task: {task}\n\n"
        "You have access to a Python interpreter via env.python(code). "
        "For math, probability, spelling, or complex logic, write a Python script to find the answer. "
        "The script should print the final answer to stdout. "
        "Return your final response as a single string containing ONLY the answer."
    )
    
    # We have 3 calls to env.small. 
    # Call 1: Generate a Python script to solve the task.
    response = env.small(prompt_plan, temperature=0.0)
    
    # If the response looks like code, run it.
    if "```python" in response:
        try:
            code = extract(response)
            result = env.python(code)
            if result["stderr"]:
                # If code failed, try one more time with a different prompt
                retry_prompt = f"The previous code failed with error: {result['stderr']}. Task: {task}. Write a corrected Python script."
                response = env.small(retry_prompt, temperature=0.0)
                if "```python" in response:
                    code = extract(response)
                    result = env.python(code)
            
            if result["stdout"].strip():
                return result["stdout"].strip()
        except Exception:
            pass

    # If code execution didn't work or wasn't provided, try to extract a direct answer
    # or ask the model to just give the answer if it's a simple text task.
    if "```python" not in response:
        # If it's not code, it might be the answer itself or a thought process.
        # Let's try to clean it.
        return response.strip().split('\n')[-1].replace('"', '').replace("'", "")

    return response.strip()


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
        + "\n\nImprove the 'solve' function. The current version fails at math, spelling, and logic. "
        "The best way to solve these is to use env.python() to write a script that calculates the answer. "
        "The 'solve' function should attempt to generate Python code, execute it, and return the output. "
        "Handle cases where the model returns text instead of code. "
        "Ensure the final output is just the answer string.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
