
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
    Answer one task. 
    Uses a 'Plan-Code-Verify' loop to overcome the small model's weaknesses in math and logic.
    """
    # Step 1: Attempt to solve via Python code generation.
    # We ask the small model to write a script that calculates the answer.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print the final answer as the ONLY output. "
        "Include all necessary logic (math, base conversion, or logic puzzles). "
        "Use only the standard library. Example: if the answer is 38, print(38)."
    )
    
    # We try to get the code from the small model.
    # Since the small model is unreliable, we give it a structure to follow.
    response = env.small(code_prompt, temperature=0.0)
    
    # Attempt to extract code from the small model's response.
    # The small model might not use triple backticks correctly, so we try to find a python block or just clean it.
    code = ""
    if "```python" in response:
        code = response.split("```python")[1].split("```")[0].strip()
    elif "```" in response:
        code = response.split("```")[1].split("```")[0].strip()
    else:
        code = response.strip()

    # Step 2: Run the code and verify.
    # We allow up to 3 attempts to refine the code if the first run fails or produces weird results.
    for _ in range(3):
        try:
            result = env.python(code)
            if result["stderr"]:
                # If there's an error, try to ask the small model to fix it.
                fix_prompt = f"The following Python code failed with error:\n{result['stderr']}\nCode:\n{code}\n\nFix it and provide only the corrected code."
                code = env.small(fix_prompt, temperature=0.0)
                # Clean code again
                if "```python" in code: code = code.split("```python")[1].split("```")[0].strip()
                elif "```" in code: code = code.split("```")[1].split("```")[0].strip()
                continue
            
            stdout = result["stdout"].strip()
            if stdout:
                # Success! Return the output.
                return stdout
        except Exception:
            pass
            
    # Step 3: Fallback. If code generation fails, try a direct small model call.
    fallback = env.small(task + "\n\nReply with only the final answer.", temperature=0.0)
    return fallback.strip()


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
        + "\n\nSTRATEGY TIPS:\n"
        "- The small model is bad at math/logic but good at writing short Python code.\n"
        "- The 'solve' function should prioritize generating a Python script to solve the task via env.python().\n"
        "- Handle potential errors in the generated code by attempting to fix them using the small model.\n"
        "- Ensure the code extracted from the small model is robust.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
