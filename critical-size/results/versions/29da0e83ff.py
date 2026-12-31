
"""Version 1. Improved solve() by using Python as a reasoning engine to mitigate the weaknesses of the small model."""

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
    Answer one task. Uses the small model to generate a Python script 
    to solve the problem, then executes it to get the exact answer.
    This overcomes the small model's weakness in math and logic.
    """
    # Step 1: Ask the small model to write a Python script to solve the task.
    # We instruct it to print the final answer to stdout.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should print ONLY the final answer to stdout. "
        "Use the standard library. If the task involves math, calculate it exactly."
    )
    
    # We allow up to 3 attempts to get a working script.
    for attempt in range(3):
        res = env.small(prompt, temperature=0.0)
        
        # Attempt to extract code from the small model's response
        # Small models might not use the exact FENCE, so we try a simple split.
        code = res
        if "```python" in res:
            code = res.split("```python")[1].split("```")[0].strip()
        elif "```" in res:
            code = res.split("```")[1].split("```")[0].strip()
        
        # Clean up potential markdown artifacts
        code = code.strip()
        
        # Run the code
        run = env.python(code)
        
        if not run["stderr"]:
            stdout = run["stdout"].strip()
            if stdout:
                return stdout
        
        # If it failed, refine the prompt slightly for the next attempt
        prompt = f"The previous code failed with error: {run['stderr']}\nTask: {task}\nRewrite the Python script to fix the error and print only the final answer."

    # Fallback: If no script works, try a direct answer from the small model.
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
        + "\n\nNote: The small model is bad at math and logic but decent at writing Python. "
        "The current strategy is to use the small model to write Python code and run it via env.python(). "
        "Improve the robustness of code extraction, error handling, or the prompting strategy.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
