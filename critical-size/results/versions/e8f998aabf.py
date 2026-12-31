
"""Version 2. Improved solve() using a robust Python execution loop and a more sophisticated error-recovery mechanism."""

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
    Answer one task using a prioritized strategy:
    1. Python-first: Attempt to solve via code. This is crucial for math, logic, and base conversion.
    2. Self-Correction: If code fails, use the error to debug.
    3. Direct Answer: If Python is clearly inappropriate or fails repeatedly, ask for a direct answer.
    """
    
    # Strategy 1: Python-driven solving
    # We ask the model to write a script that is robust and handles edge cases.
    # We instruct it to include internal verification/checks if possible.
    python_prompt = (
        "Solve the following task by writing a Python script. "
        "The script must print ONLY the final answer to stdout. "
        "For math, logic, or probability, use loops, combinatorics, or brute force if necessary. "
        "For base conversions, use integer arithmetic. "
        "For string manipulations, use Python's string methods. "
        "The script must be self-contained and use only the standard library.\n\n"
        "TASK: " + task + "\n\n"
        "Python script:"
    )
    
    code = env.small(python_prompt, temperature=0.0)
    
    def clean_code(text):
        if "```python" in text:
            text = text.split("```python")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]
        return text.strip()

    current_code = clean_code(code)

    # We have up to 6 python runs allowed per task.
    # We use up to 3 attempts for code refinement.
    for attempt in range(3):
        try:
            res = env.python(current_code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                # Basic validation: if stdout is empty, the script didn't print anything.
                if stdout:
                    # Check if the answer looks like a fraction or a number
                    return stdout
            
            # If we reach here, the code failed or produced no output.
            # Attempt to fix.
            error_msg = res["stderr"] if res["stderr"] else "No output produced."
            fix_prompt = (
                "The following Python code failed to solve the task.\n"
                "TASK: " + task + "\n"
                "CODE:\n" + current_code + "\n"
                "ERROR/OUTPUT:\n" + error_msg + "\n"
                "Please provide only the corrected Python code that prints the final answer to stdout."
            )
            current_code = clean_code(env.small(fix_prompt, temperature=0.0))
        except Exception:
            break

    # Strategy 2: Fallback to direct small model answering
    # If Python fails, we try a direct approach, but we prompt it to be careful about formatting.
    fallback_prompt = (
        "Solve this task. Provide only the final answer, no explanation.\n"
        "TASK: " + task
    )
    direct_ans = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Clean up common LLM artifacts in direct answers
    if direct_ans.startswith("Answer: "): direct_ans = direct_ans[8:]
    if direct_ans.startswith("The answer is "): direct_ans = direct_ans[14:]
    
    return direct_ans

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += (
                f"TASK: {r['task']}\n"
                f"EXPECTED: {r['expected']}\n"
                f"GOT: {r['got']}\n"
                f"ERROR: {r.get('error', 'None')}\n"
                "-------------------\n"
            )

    prompt = (
        "You are an expert AI developer. You are improving an autonomous agent.\n"
        "The agent uses a 'small' model for tasks and a 'big' model for self-improvement.\n"
        "The 'small' model is weak at math and spelling but good at Python.\n"
        "The 'solve' function must maximize its success rate across diverse tasks.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + 
        error_analysis +
        "\n\nIMPROVEMENT STRATEGY:\n"
        "1. The current version failed on math (dice probability), base conversion, and string manipulation.\n"
        "2. Ensure the Python strategy is extremely robust. If the small model provides code with markdown, strip it.\n"
        "3. If Python fails, the fallback must be very clean. If the task is 'spell backward', Python is actually better than the small model's direct response.\n"
        "4. Consider a 'hybrid' approach: if the task looks like it needs math or logic, force a Python attempt first. If it's a simple string task, Python is still safer.\n"
        "5. Improve the 'clean_code' logic to be more resilient.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
