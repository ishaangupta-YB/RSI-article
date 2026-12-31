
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
    Solve tasks by attempting to generate and execute a Python script.
    If the script fails or the model struggles, it falls back to a direct answer.
    """
    # The small model is better at writing code than doing mental math or complex logic.
    # We explicitly ask for a script that prints the result.
    prompt = (
        f"Solve the following task using a Python script:\n{task}\n\n"
        "The script must print ONLY the final answer to stdout. "
        "Do not include explanations. Use only the standard library."
    )
    
    # Try to get code from the small model
    response = env.small(prompt, temperature=0.0)
    
    # Extract code from markdown blocks if present
    code = response
    if "```python" in response:
        code = response.split("```python")[1].split("```")[0]
    elif "```" in response:
        code = response.split("```")[1].split("```")[0]
    
    # Execute the code
    try:
        res = env.python(code)
        stdout = res.get("stdout", "").strip()
        stderr = res.get("stderr", "").strip()
        
        if stdout and not stderr:
            return stdout
        
        # If there was an error, try one fix attempt
        if stderr:
            fix_prompt = (
                f"The following Python code failed:\n{code}\n\n"
                f"Error: {stderr}\n\n"
                f"Task: {task}\n\n"
                "Please provide the corrected Python code. Print only the answer."
            )
            fix_response = env.small(fix_prompt, temperature=0.0)
            if "```python" in fix_response:
                code = fix_response.split("```python")[1].split("```")[0]
            elif "```" in fix_response:
                code = fix_response.split("```")[1].split("```")[0]
            else:
                code = fix_response
            
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            if stdout:
                return stdout
    except Exception:
        pass

    # Final fallback: ask the model for the answer directly
    # We use a prompt that encourages precision.
    fallback_prompt = f"{task}\n\nProvide only the final answer. No explanation."
    return env.small(fallback_prompt, temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. The goal is generalizability.\n\n"
        "Current Strategy: Use a small model to write Python code, execute it, and fallback to direct answers.\n"
        "Analysis of failures: The small model sometimes writes code that doesn't solve the specific task "
        "or fails to extract the answer correctly.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED CASES:\n" + cases +
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
