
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
    Solve a task by iterating between code generation and execution.
    The small model is used to write Python scripts, which are more reliable 
    for logic, math, and string manipulation.
    """
    # We use a loop to allow the small model to self-correct based on Python errors
    # or unexpected output.
    current_code = ""
    last_error = ""
    
    for attempt in range(3):
        if attempt == 0:
            prompt = (
                f"Solve this task: {task}\n"
                "Write a Python script that prints the final answer to stdout. "
                "The script must be self-contained and use only the standard library. "
                "Print ONLY the final answer. Do not include explanations."
            )
        else:
            prompt = (
                f"The previous code failed or gave the wrong result.\n"
                f"Task: {task}\n"
                f"Previous Code:\n{current_code}\n"
                f"Error/Output: {last_error}\n"
                "Write a corrected Python script that prints only the final answer."
            )
        
        response = env.small(prompt, temperature=0.0)
        
        # Extract code from markdown blocks
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0]
        elif "```" in response:
            code = response.split("```")[1].split("```")[0]
        else:
            code = response
        
        current_code = code
        try:
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            stderr = res.get("stderr", "").strip()
            
            if stderr:
                last_error = stderr
                continue
            if stdout:
                return stdout
            else:
                last_error = "No output produced."
        except Exception as e:
            last_error = str(e)

    # Final fallback: ask the model for a direct answer if code execution fails
    return env.small(task + "\n\nProvide only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file based on performance report."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "Your goal is to improve solve() to handle a wider variety of tasks (logic, math, string manipulation).\n"
        "Current strategy: Generate Python code via a small model and execute it.\n"
        "Improve the robustness of code extraction, error handling, and prompt engineering for the small model.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED CASES:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
