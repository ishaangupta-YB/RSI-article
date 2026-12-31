
"""Version 1. Improved solve() to use Python for reasoning and calculation."""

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
    Uses a 'Chain of Thought' approach with Python execution to handle 
    math, counting, and logic tasks that the small model fails at.
    """
    
    # Step 1: Ask the small model to write a Python script to solve the task.
    # We instruct it to print only the final result.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script that calculates the answer to this task. "
        "The script should print ONLY the final answer as a string. "
        "Do not include explanations, just the code. "
        "If the task requires counting characters, use string methods. "
        "If it requires math, use standard operators."
    )
    
    code_response = env.small(prompt, temperature=0.0)
    
    # Try to clean the code response (it might contain markdown)
    clean_code = code_response
    if "```python" in code_response:
        clean_code = code_response.split("```python")[1].split("```")[0].strip()
    elif "```" in code_response:
        clean_code = code_response.split("```")[1].split("```")[0].strip()

    # Step 2: Execute the code.
    # We allow up to 3 attempts to fix the code if it fails.
    for attempt in range(3):
        res = env.python(clean_code)
        if not res["stderr"]:
            stdout = res["stdout"].strip()
            if stdout:
                return stdout
        
        # If failed, ask small model to fix it
        fix_prompt = (
            f"The following Python code failed to solve the task: {task}\n"
            f"Code:\n{clean_code}\n"
            f"Error:\n{res['stderr']}\n"
            f"Output:\n{res['stdout']}\n"
            "Rewrite the code to fix the error and solve the task. "
            "Return only the code block."
        )
        code_response = env.small(fix_prompt, temperature=0.0)
        if "```python" in code_response:
            clean_code = code_response.split("```python")[1].split("```")[0].strip()
        elif "```" in code_response:
            clean_code = code_response.split("```")[1].split("```")[0].strip()
        else:
            clean_code = code_response.strip()

    # Step 3: Fallback. If Python fails, try a direct small model query.
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
