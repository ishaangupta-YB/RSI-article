
"""Version 1. Improved solve() using a Python-driven reasoning loop and improved improve() with error analysis."""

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
    Answer one task. 
    Uses a multi-step approach:
    1. Attempt to generate a Python script to solve the problem via env.small.
    2. Run the script via env.python.
    3. If it fails or errors, use the error/output to refine the script.
    4. If Python is not viable, fall back to direct small model answering.
    """
    
    # Strategy 1: Try to solve via Python code generation
    # We ask the small model to write a complete script that prints the answer.
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script must print ONLY the final answer to stdout. "
        "Do not include any explanation or extra text in the output.\n\n"
        "TASK: " + task + "\n\n"
        "Python script:"
    )
    
    code_attempt = env.small(prompt, temperature=0.0)
    
    # Try to extract code from the small model's response (it might include markdown)
    clean_code = code_attempt
    if "```python" in code_attempt:
        clean_code = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        clean_code = code_attempt.split("```")[1].split("```")[0].strip()

    # We'll try up to 3 execution attempts
    for _ in range(3):
        try:
            res = env.python(clean_code)
            if res["stderr"] == "":
                ans = res["stdout"].strip()
                if ans:
                    return ans
            else:
                # If error, try to ask the model to fix the code
                fix_prompt = (
                    "The following Python code failed to solve the task.\n"
                    "TASK: " + task + "\n"
                    "CODE:\n" + clean_code + "\n"
                    "ERROR:\n" + res["stderr"] + "\n"
                    "Please provide only the corrected Python code that prints the final answer."
                )
                clean_code = env.small(fix_prompt, temperature=0.0)
                if "```python" in clean_code:
                    clean_code = clean_code.split("```python")[1].split("```")[0].strip()
                elif "```" in clean_code:
                    clean_code = clean_code.split("```")[1].split("```")[0].strip()
        except Exception as e:
            # If the python execution itself crashed or code was invalid
            break

    # Strategy 2: Fallback to direct small model answering if code fails
    fallback_prompt = task + "\n\nReply with only the final answer."
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Analyze failures more deeply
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
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + 
        error_analysis +
        "\n\nImprove the 'solve' function's ability to use 'env.python' to solve complex tasks (math, logic, base conversion, etc.) "
        "and its ability to recover from errors. Ensure 'improve' remains robust.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    return extract(env.big(prompt))
