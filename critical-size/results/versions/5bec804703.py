
"""Version 1. Improved solve() using a Python-based reasoning loop to handle arithmetic and logic tasks."""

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
    """Answer one task using a Python-based verification loop."""
    
    # Strategy: Use the small model to write a Python script that solves the task.
    # This overcomes the small model's weakness in arithmetic and logic.
    
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script that calculates the answer to this task. "
        "The script should print the final answer as its only output. "
        "Use only the standard library. "
        "Example: If the task is 'What is 2+2?', the script should be 'print(2+2)'."
    )
    
    # Attempt 1: Direct code generation
    code_resp = env.small(prompt, temperature=0.0)
    
    # Try to find a python block in the small model's response
    import re
    code_match = re.search(r"```python\s*(.*?)\s*```", code_resp, re.DOTALL)
    code = code_match.group(1) if code_match else code_resp.strip()
    
    # Clean up potential markdown/text if the small model didn't follow instructions perfectly
    if "print(" not in code and "import " not in code and len(code) > 50:
        # Fallback: ask for just the code if it provided prose
        code_resp = env.small("Provide ONLY the Python code to solve this task. No explanation.\n" + prompt, temperature=0.0)
        code_match = re.search(r"```python\s*(.*?)\s*```", code_resp, re.DOTALL)
        code = code_match.group(1) if code_match else code_resp.strip()

    try:
        # Run the generated code
        result = env.python(code)
        if result["stderr"]:
            # Attempt 2: If it failed, try to fix it using the error message
            fix_prompt = f"The following code failed:\n{code}\nError: {result['stderr']}\nFix it and return only the corrected code."
            code_resp = env.small(fix_prompt, temperature=0.0)
            code_match = re.search(r"```python\s*(.*?)\s*```", code_resp, re.DOTALL)
            code = code_match.group(1) if code_match else code_resp.strip()
            result = env.python(code)
            
        if result["stdout"]:
            # Return the cleaned stdout
            return result["stdout"].strip().split('\n')[0]
    except Exception:
        pass

    # Final fallback: If code fails, try a direct small model call
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function to be more robust. Currently, it tries to use Python code to solve tasks, but it might fail to extract code or handle errors. Consider better regex, more robust error handling, or a multi-step reasoning approach. "
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
