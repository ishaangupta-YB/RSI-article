
FENCE = "`" * 3

def extract(reply):
    """
    Robustly extract Python code from a reply.
    Handles various markdown formats and removes surrounding text.
    """
    # Normalize line endings
    reply = reply.replace('\r\n', '\n')
    
    # Pattern for fenced code blocks
    import re
    # Look for ```python ... ``` or ``` ... ```
    # We try to find the first python block, or any code block if python is missing but code exists.
    
    # Try to find ```python
    match = re.search(r'```python\s*\n?(.*?)\n?```', reply, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # Try to find generic ```
    match = re.search(r'```\s*\n?(.*?)\n?```', reply, re.DOTALL)
    if match:
        code = match.group(1).strip()
        # Basic check to ensure it looks like python code
        if 'def ' in code or 'print(' in code or 'import ' in code:
            return code

    # Fallback: If no fences, try to find a block of code between backticks or just take the whole thing if it looks like code
    # This is risky but necessary if the model fails formatting
    if 'def solve' in reply:
        return reply

    # Last resort: Try to extract lines that look like python
    lines = reply.split('\n')
    code_lines = []
    in_code = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith('```'):
            if not in_code:
                in_code = True
            else:
                in_code = False
            continue
        if in_code:
            code_lines.append(line)
    
    if code_lines:
        return '\n'.join(code_lines).strip()

    raise ValueError("No code block found in reply")

def solve(task, env):
    """
    Answer one task.
    Strategy:
    1. Construct a prompt that asks the small model to write a Python script.
    2. The script must parse the task (if needed) and solve it using Python's precise logic.
    3. Execute the script using env.python.
    4. Return the stdout.
    """
    
    # Construct a prompt that forces the model to write code, not text answers.
    # We explicitly tell it to handle the specific task provided.
    prompt = (
        f"Write a Python 3 script to solve the following problem. "
        f"The script must print ONLY the final answer to stdout. "
        f"Do not print any explanations, labels, or extra text. "
        f"The script must be self-contained and use only the standard library. "
        f"Use Python's precise arithmetic and string handling. Do not rely on the model's text generation for math or spelling.\n\n"
        f"Problem:\n{task}\n\n"
        f"Your code must start immediately with 'print(' or 'result = ' and end with 'print(result)'.\n"
        f"Example format:\n"
        f"print(1+1)\n"
        f"Code:\n"
    )
    
    max_attempts = 2
    last_error = None
    
    for attempt in range(max_attempts):
        try:
            # Get code from small model
            raw_code = env.small(prompt, temperature=0.0, max_tokens=400, system=None)
            
            # Extract code robustly
            code = extract(raw_code)
            
            # Execute code
            result = env.python(code, stdin="")
            
            if result["stderr"]:
                last_error = result["stderr"]
                # If syntax error or runtime error, try to clean or re-prompt?
                # Given the constraints, we try to clean the code by removing comments or extra lines if possible,
                # but the model is small. Let's try to just re-run with a cleaner prompt in the next iteration if we can.
                # However, we only have 1 python call per task usually? No, 6 runs.
                # But we are limited by the small model calls too (3 calls).
                # Let's just return the error if it fails twice.
                if attempt < max_attempts - 1:
                    # Try to fix common issues by modifying the prompt slightly or code?
                    # Actually, let's try to fix the code if it has obvious syntax errors by stripping non-code
                    # But extract() should have done that.
                    # Let's try to re-run the extraction with a simpler prompt if the first one failed?
                    # No, let's just try to run the extracted code again to be sure.
                    # If it still fails, we return the error.
                    pass
                else:
                    return f"Execution Error: {last_error}"
            else:
                return result["stdout"].strip()
                
        except Exception as e:
            last_error = str(e)
            if attempt < max_attempts - 1:
                continue
            return f"Extraction/Generation Error: {last_error}"

    return f"Failed after attempts: {last_error}"

def improve(source, report, env):
    """
    Write a better version of this file.
    Analyze failures and provide specific instructions for the next version.
    """
    wrong = [r for r in report["results"] if not r["correct"]]
    # Take up to 3 distinct failure modes if possible
    cases = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\nERROR: {r.get('error', 'None')}"
        for r in wrong[:3]
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nCRITICAL INSTRUCTIONS FOR NEW VERSION:\n"
        "1. The small model is weak at math and spelling. NEVER let it output the answer directly as text.\n"
        "2. ALWAYS generate a Python script using env.small, then execute it with env.python.\n"
        "3. The prompt to the small model must be extremely strict: 'Write a script that prints ONLY the answer'.\n"
        "4. The code extraction logic must be robust against markdown, extra text, and missing fences.\n"
        "5. If the small model produces code with errors, the solve() function should handle the error gracefully or try a cleaner prompt.\n"
        "6. Do not use complex logic in the prompt; let the Python interpreter do the work.\n"
        "7. Ensure the final file is valid Python syntax.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
