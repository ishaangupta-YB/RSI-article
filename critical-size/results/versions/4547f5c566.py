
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
    The small model is decent at Python but poor at mental math.
    Strategy:
    1. Prompt the model to write a robust Python script that handles the logic.
    2. Use a strict output format: only the final result.
    3. Implement a loop that feeds errors back to the model for self-correction.
    4. Ensure the code handles edge cases (like hex, bases, or precision).
    """
    
    system_prompt = (
        "You are a professional Python programmer. Solve the user's task by writing a "
        "Python script that computes the answer and prints it to stdout. "
        "Requirements:\n"
        "1. The output must be ONLY the final answer (no explanation, no 'The answer is...').\n"
        "2. For probability, use floating point or fractions as requested.\n"
        "3. For base conversions or hex, use Python's built-in functions carefully.\n"
        "4. Ensure the final print() statement contains only the result."
    )
    
    # We use a structured prompt to encourage the model to think about the logic before coding
    prompt = (
        f"TASK: {task}\n\n"
        "Write a Python script to solve this. The script should print the final answer to stdout."
    )
    
    attempts = 0
    max_attempts = 3
    last_error = ""
    last_code = ""

    while attempts < max_attempts:
        if last_error:
            current_prompt = (
                f"Your previous code failed or produced an incorrect result.\n"
                f"Error/Issue: {last_error}\n"
                f"Previous Code:\n{last_code}\n\n"
                f"TASK: {task}\n\n"
                "Please provide a corrected Python script. Print only the result."
            )
        else:
            current_prompt = prompt

        response = env.small(current_prompt, temperature=0.0, system=system_prompt)
        
        # Extraction logic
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
            # Check for common small-model hallucinations (e.g., printing the task)
            if len(stdout) < 1000: # Basic sanity check
                return stdout
        
        last_error = stderr if stderr else f"No output produced. Stdout was: {stdout}"
        attempts += 1

    # Final fallback: If code fails, try a direct answer request as a last resort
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
