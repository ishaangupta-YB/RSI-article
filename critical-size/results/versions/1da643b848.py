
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
    The small model is best at Python. To maximize accuracy:
    1. Use a system prompt that enforces strict output and robust logic.
    2. Use a loop that catches both runtime errors and 'silent' failures (empty output).
    3. Feed the error back to the model for self-correction.
    4. Handle common formatting pitfalls (like hex prefixes).
    """
    
    system_prompt = (
        "You are an expert Python programmer. Your goal is to solve the task by writing "
        "a script that prints the final answer to stdout. \n"
        "Guidelines:\n"
        "- Print ONLY the final answer. No explanation, no markdown.\n"
        "- Use the 'fractions' module for probability to avoid precision issues, then convert to float/decimal if needed.\n"
        "- For hexadecimal tasks, ensure the output format matches the requirement (e.g., 0x prefix).\n"
        "- Use robust algorithms. If the task is a puzzle, simulate it or use a known formula."
    )
    
    prompt = (
        f"TASK: {task}\n\n"
        "Write a Python script to solve this. The script must print only the final answer."
    )
    
    attempts = 0
    max_attempts = 3
    last_error = ""
    last_code = ""

    while attempts < max_attempts:
        if last_error:
            current_prompt = (
                f"Your previous code failed or produced wrong output.\n"
                f"ERROR/ISSUE: {last_error}\n"
                f"PREVIOUS CODE:\n{last_code}\n\n"
                f"TASK: {task}\n\n"
                "Please provide a corrected Python script. Print only the result."
            )
        else:
            current_prompt = prompt

        response = env.small(current_prompt, temperature=0.0, system=system_prompt)
        
        # Extract code from markdown blocks or raw text
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0]
        elif "```" in response:
            code = response.split("```")[1].split("```")[0]
        else:
            code = response
        
        last_code = code
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "").strip()
        
        if stdout and not stderr:
            # Basic sanity check: if the task asks for hex and we didn't provide 0x, 
            # we might need a correction, but usually, we trust the stdout.
            return stdout
        
        last_error = stderr if stderr else "The code ran but produced no output."
        attempts += 1

    # Final fallback: try asking for the answer directly if code generation fails
    fallback_prompt = f"Solve this task. Provide only the final answer string. No explanation.\n\nTASK: {task}"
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
