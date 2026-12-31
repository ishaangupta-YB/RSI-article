
"""Version 1: Self-improving agent with Python-based reasoning loop."""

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
    Answer one task using a ReAct-style approach: 
    1. Generate a Python script to solve the problem.
    2. Run the script.
    3. Use the output to formulate the final answer.
    """
    # Step 1: Ask the small model to write a Python script to solve the task.
    # We instruct it to print the final answer clearly.
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script should perform all necessary calculations or logic "
        "and print the final answer as the very last line of its output.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON SCRIPT:"
    )
    
    # We allow up to 3 attempts to get a working script.
    for _ in range(3):
        response = env.small(prompt, temperature=0.0)
        
        # Try to extract code from the small model's response
        code = ""
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0].strip()
        elif "```" in response:
            code = response.split("```")[1].split("```")[0].strip()
        else:
            code = response.strip()

        if code:
            # Step 2: Execute the script
            result = env.python(code)
            stdout = result["stdout"].strip()
            stderr = result["stderr"].strip()

            if not stderr:
                # If successful, return the stdout as the answer
                # We take the last line in case of extra prints
                return stdout.splitlines()[-1].strip()
            else:
                # If it failed, update the prompt to include the error and try again
                prompt = (
                    "Your previous Python script failed with an error:\n" + stderr + "\n"
                    "Please fix the script and provide the corrected version. "
                    "Ensure it prints only the final answer.\n\n"
                    "TASK: " + task + "\n\n"
                    "CORRECTED PYTHON SCRIPT:"
                )
            
    # Fallback: if code execution fails, try one last direct small model call
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "The goal is to make solve() more robust and accurate across diverse tasks "
        "(math, counting, logic, coding, etc.).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the 'solve' function. Currently, it tries to use a Python execution loop. "
        "Consider better ways to handle code extraction, error recovery, or prompting the small model. "
        "The small model is weak at math and spelling but good at writing code. "
        "Ensure the new version is more general and resilient.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    return extract(env.big(prompt))
