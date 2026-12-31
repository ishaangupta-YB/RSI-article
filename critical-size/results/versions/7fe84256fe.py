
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
    The small model is good at Python but bad at mental math.
    Strategy:
    1. Use a system prompt that enforces strict output and robust coding practices.
    2. Use a loop that allows the model to fix its code based on stderr.
    3. Handle common pitfalls (like base conversion, hex formatting, and probabilities).
    4. If Python fails, attempt a direct answer as a last resort.
    """
    
    system_prompt = (
        "You are an expert Python programmer. Solve the task by writing a script "
        "that prints the final answer to stdout. \n"
        "Guidelines:\n"
        "- Output ONLY the final answer. No explanations.\n"
        "- For probabilities, use float or simplified fractions as requested.\n"
        "- For hex values, ensure the prefix '0x' is included if required by the task.\n"
        "- Use the 'math' and 'itertools' modules for combinatorial problems.\n"
        "- Use 'fractions.Fraction' for exact probability calculations."
    )
    
    # We provide a clear prompt to ensure the model focuses on the logic
    prompt = f"TASK: {task}\n\nWrite a Python script to solve this. The script must print the final answer to stdout. Use the standard library."
    
    attempts = 0
    max_attempts = 3
    last_error = ""
    last_code = ""

    while attempts < max_attempts:
        if last_error:
            current_prompt = (
                f"Your previous code failed:\n{last_error}\n\n"
                f"TASK: {task}\n\nFix the code and provide the complete corrected script."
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
        
        if not code:
            attempts += 1
            continue

        last_code = code
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "").strip()
        
        # If it produced output and no error, we return it
        if stdout and not stderr:
            return stdout
        
        # Otherwise, feed the error back to the model
        last_error = stderr if stderr else f"No output produced. stdout: {stdout}"
        attempts += 1

    # Final fallback: If Python failed, ask the model for the answer directly.
    # This helps if the model is struggling to write the code but knows the answer.
    fallback_prompt = f"Solve this task and provide ONLY the final answer string: {task}"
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
