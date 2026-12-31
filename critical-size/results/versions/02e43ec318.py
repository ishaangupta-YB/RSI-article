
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
    The small model is weak at logic/arithmetic but good at Python.
    To improve reliability, we:
    1. Use a more rigorous prompt for code generation.
    2. Implement a retry loop: if the code fails or produces no output, 
       we ask the model to fix its own code based on the error.
    3. Request specific formats (like fractions) explicitly.
    """
    
    system_prompt = (
        "You are a precise Python programmer. Solve the user's task by writing a "
        "Python script that calculates the answer and prints it to stdout. "
        "The output must be ONLY the final answer. "
        "For probability tasks, use the 'fractions' module to output reduced fractions. "
        "For string manipulation, be careful with indices and case sensitivity."
    )
    
    prompt = f"TASK: {task}\n\nWrite a Python script to solve this. Print only the result."
    
    code = None
    attempts = 0
    max_attempts = 3
    last_error = ""

    while attempts < max_attempts:
        # If we have an error, ask the model to fix the code
        if last_error:
            current_prompt = (
                f"Your previous code failed with this error:\n{last_error}\n\n"
                f"TASK: {task}\n\nPlease provide a corrected Python script. "
                "Print only the result."
            )
        else:
            current_prompt = prompt

        response = env.small(current_prompt, temperature=0.0, system=system_prompt)
        
        # Extract code
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0]
        elif "```" in response:
            code = response.split("```")[1].split("```")[0]
        else:
            code = response

        # Run code
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "").strip()
        
        if stdout and not stderr:
            return stdout
        
        last_error = stderr if stderr else "No output produced."
        attempts += 1

    # Final fallback: direct answer request
    fallback_prompt = f"{task}\n\nProvide the final answer as a short string. No explanation."
    return env.small(fallback_prompt, temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The current strategy uses the small model to generate Python code. "
        "Refine the prompting, error handling, and the loop to ensure the small model's code is correct.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
