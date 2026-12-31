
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
    Strategy:
    1. Use a system prompt that forces the small model to act as a Python expert.
    2. Use a 'Chain of Thought' approach within the Python code (comments) to help the model reason.
    3. Implement a robust retry loop that feeds stderr back to the model.
    4. Add a final validation step to ensure the output is clean.
    """
    
    system_prompt = (
        "You are an expert Python programmer. Your goal is to solve a task by writing a script "
        "that prints the final answer to stdout. \n"
        "Rules:\n"
        "1. Use only standard library modules.\n"
        "2. If the task asks for a fraction, use the 'fractions' module or format the result as 'a/b'.\n"
        "3. If the task is a cipher or string puzzle, write a script to iterate through possibilities or apply the logic.\n"
        "4. Ensure the final output is ONLY the answer, with no explanation or extra text."
    )
    
    # Initial prompt encourages the model to think through the logic in comments before coding.
    prompt = (
        f"TASK: {task}\n\n"
        "Write a Python script to solve this. "
        "Include brief comments explaining your logic, then print only the final result."
    )
    
    attempts = 0
    max_attempts = 3
    last_error = ""
    last_code = ""

    while attempts < max_attempts:
        if last_error:
            current_prompt = (
                f"Your previous code failed:\n{last_error}\n\n"
                f"TASK: {task}\n\n"
                "Please provide a corrected Python script. Print only the result."
            )
        else:
            current_prompt = prompt

        response = env.small(current_prompt, temperature=0.0, system=system_prompt)
        
        # Extract code from markdown blocks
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
        
        # If we have a result and no error, we return it.
        # If we have a result but also an error, we treat it as a failure to be safe.
        if stdout and not stderr:
            return stdout
        
        last_error = stderr if stderr else ("No output produced." if not stdout else f"Output: {stdout}")
        attempts += 1

    # Final fallback: ask the model for the answer directly if code generation fails
    fallback_prompt = f"The Python code failed. Based on the task: '{task}', what is the final answer? Provide only the answer string."
    return env.small(fallback_prompt, temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The current strategy uses a small model to generate Python code with a retry loop.\n"
        "Refine the prompting to make the small model more reliable (e.g., better system prompts, better error handling, or better fallback strategies).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
