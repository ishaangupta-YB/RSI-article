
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
    The small model is better at writing code than reasoning.
    We use a robust loop to:
    1. Prompt for a Python script that solves the task.
    2. Execute the script and handle errors.
    3. If it fails or produces no output, feed the error back to the model.
    4. Use specific instructions for fractions and formatting.
    """
    
    system_prompt = (
        "You are a world-class Python programmer. Solve the user's task by writing a "
        "Python script that prints the final answer to stdout. "
        "Guidelines:\n"
        "- Output ONLY the final answer string.\n"
        "- For probability, use the 'fractions' module to output reduced fractions (e.g., '1/6').\n"
        "- For lists/strings, follow the requested format exactly.\n"
        "- Ensure the code is self-contained and handles all logic internally."
    )
    
    # Initial prompt emphasizing the need for a script
    prompt = (
        f"TASK: {task}\n\n"
        "Write a Python script to solve this. The script must print the final answer "
        "and nothing else. Do not explain the code."
    )
    
    attempts = 0
    max_attempts = 3
    last_error = ""
    last_code = ""

    while attempts < max_attempts:
        if last_error:
            current_prompt = (
                f"Your previous code failed.\nERROR: {last_error}\nCODE:\n{last_code}\n\n"
                f"TASK: {task}\n\nFix the code. Print only the result."
            )
        else:
            current_prompt = prompt

        response = env.small(current_prompt, temperature=0.0, system=system_prompt)
        
        # Robust code extraction
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0].strip()
        elif "```" in response:
            code = response.split("```")[1].split("```")[0].strip()
        else:
            code = response.strip()
        
        last_code = code
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "").strip()
        
        # We accept the result if there is stdout and no stderr
        if stdout and not stderr:
            return stdout
        
        # If stdout is empty but stderr is also empty, it's a logic error (no print)
        if not stdout and not stderr:
            last_error = "The code ran but produced no output. Ensure you use print()."
        else:
            last_error = stderr
            
        attempts += 1

    # Final fallback: Ask the model for the answer directly if code generation fails
    fallback_prompt = (
        f"Solve this task. Provide only the final answer as a short string.\n"
        f"TASK: {task}"
    )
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
