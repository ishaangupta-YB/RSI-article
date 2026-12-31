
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
    """
    Answer one task using a Chain-of-Thought approach and Python verification.
    The small model is weak at math/logic, so we use it to write Python code 
    to solve the problem instead of guessing the answer directly.
    """
    # Step 1: Try to generate a Python script that solves the task.
    # We prompt the small model to think step-by-step and output a script.
    prompt = (
        "Solve the following task by writing a Python script that calculates the answer. "
        "The script should print the final answer as its only output. "
        "Task: " + task + "\n\n"
        "Provide your solution in a single code block starting with ```python."
    )
    
    # We use a loop to allow for one retry if the first code attempt fails.
    for attempt in range(2):
        response = env.small(prompt, temperature=0.0)
        
        # Try to extract code from the response
        try:
            if "```python" in response:
                code = response.split("```python")[1].split("```")[0].strip()
            elif "```" in response:
                code = response.split("```")[1].split("```")[0].strip()
            else:
                code = response.strip()
            
            # Run the code
            result = env.python(code)
            if result["stderr"] == "":
                ans = result["stdout"].strip()
                if ans:
                    return ans
            
            # If we got here, the code failed. Update prompt for retry.
            prompt = (
                "Your previous Python code failed or didn't produce the right output. "
                "Error: " + result["stderr"] + "\n"
                "Task: " + task + "\n"
                "Please write a corrected Python script. Output only the code block."
            )
        except Exception:
            continue

    # Step 2: Fallback to direct answering if code generation fails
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
        + "\n\nSTRATEGY: The current solve() uses Python to solve tasks, but it might fail if the small model's code is poor or if it doesn't handle specific formats. Improve the prompting, the way code is extracted, or the way the agent handles errors. "
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to brainstorm improvements
    return extract(env.big(prompt))
