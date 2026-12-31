
"""Version 1. Improved solve() with a Python-based reasoning loop and improved improve() with error analysis."""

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
    Answer one task using a multi-step approach:
    1. Use the small model to generate a Python script that solves the problem.
    2. Run the script using env.python.
    3. If it fails or returns an error, try to fix it.
    4. If no script is suitable, fallback to a direct small model call.
    """
    
    # Step 1: Try to generate a Python script to solve the task
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should print the final answer to stdout. "
        "Use only the standard library. "
        "Example: if the task is 'What is 2+2?', print 4."
    )
    
    script_reply = env.small(prompt, temperature=0.0)
    
    # Try to extract and run the script up to 3 times
    for _ in range(3):
        try:
            # Attempt to extract code from the small model's response
            # The small model might not use fences perfectly, so we look for code blocks
            if "```python" in script_reply:
                code = script_reply.split("```python")[1].split("```")[0].strip()
            elif "```" in script_reply:
                code = script_reply.split("```")[1].split("```")[0].strip()
            else:
                # Fallback: if no fences, the whole reply might be code
                code = script_reply.strip()
            
            # Clean up potential markdown artifacts
            if code.startswith("python"): code = code[6:].strip()

            result = env.python(code)
            
            if result["stderr"] == "":
                stdout = result["stdout"].strip()
                if stdout:
                    # Verification: Does the stdout look like a plausible answer?
                    # We'll return it, but we could theoretically try to verify it.
                    return stdout
            
            # If we reach here, the script failed. Try to ask for a fix.
            prompt = (
                f"The following Python code failed to solve the task.\n"
                f"Task: {task}\n"
                f"Code:\n{code}\n"
                f"Error: {result['stderr']}\n"
                f"Output: {result['stdout']}\n\n"
                "Rewrite the Python script to fix the error and solve the task. "
                "Only provide the code block."
            )
            script_reply = env.small(prompt, temperature=0.0)
            
        except Exception:
            # If extraction or execution fails, try to ask for a fix
            prompt = f"The previous attempt failed. Task: {task}. Please provide the correct Python code to solve it."
            script_reply = env.small(prompt, temperature=0.0)
            continue

    # Step 2: Fallback to direct answer if Python approach fails
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Analyze errors more deeply
    error_analysis = ""
    for r in wrong:
        error_analysis += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"
        if r.get("error"):
            error_analysis += f"ERROR: {r['error']}\n"

    prompt = (
        "You are an autonomous agent that improves its own code. Your goal is to maximize the score in solve().\n"
        "The current version of solve() uses a Python-execution loop to handle tasks, which is better for "
        "math and logic, but it might fail if the small model produces bad code or fails to extract it.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n"
        + "DETAILED ERROR ANALYSIS:\n" + error_analysis
        + "\n\nINSTRUCTIONS:\n"
        "1. Analyze why the current solve() failed (e.g., bad code generation, extraction errors, logic errors).\n"
        "2. Improve the solve() function's robustness (e.g., better code extraction, more retries, better prompting).\n"
        "3. Improve the improve() function to be more analytical.\n"
        "4. Ensure the code is a single, valid Python file.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
