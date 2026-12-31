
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
    """Answer one task. Return the answer as a string."""
    # Strategy:
    # 1. Construct a prompt that explicitly asks for a Python script to solve the task.
    # 2. Emphasize that the script must handle the logic internally (loops, math, string parsing)
    #    and only print the final answer.
    # 3. Use the small model to generate the code.
    # 4. Run the code using env.python.
    # 5. Extract the stdout.
    # 6. If the code fails, try to refine the prompt or the code (though with limited calls, 
    #    a strong initial prompt is key).
    
    prompt = (
        f"Write a complete, self-contained Python script to solve the following problem. "
        f"The script must:\n"
        f"1. Define the logic to solve the problem described below.\n"
        f"2. Use only the Python standard library.\n"
        f"3. Handle all calculations, string manipulations, and logic internally. "
        f"Do NOT rely on the model's text output to perform calculations.\n"
        f"4. Print ONLY the final answer to stdout. Do not print any explanatory text, "
        f"labels, or extra newlines unless the answer format requires it (e.g., a list).\n"
        f"5. Ensure the output format matches exactly what is expected (e.g., no 'Answer: ' prefix).\n\n"
        f"Problem:\n{task}\n\n"
        f"Write the code now. Enclose the code in triple backticks if necessary, but ensure the code itself is valid Python.\n"
        f"Code:\n"
    )
    
    # Try to get the code
    code = env.small(prompt, temperature=0.0, max_tokens=400, system=None)
    
    # Clean the code: remove markdown fences if present
    clean_code = code
    if "```python" in clean_code:
        clean_code = clean_code.split("```python")[1].split("```")[0].strip()
    elif "```" in clean_code:
        clean_code = clean_code.split("```")[1].split("```")[0].strip()
    
    # Run the code
    result = env.python(clean_code, stdin="")
    
    if result["stderr"]:
        # If there's an error, we have limited retries.
        # Let's try to fix common syntax errors or missing logic by refining the prompt slightly 
        # or just trying to parse the error and re-generate? 
        # Given the constraints (3 calls to small, 6 to python), we should be careful.
        # However, the first attempt might fail if the small model hallucinates a syntax error.
        # Let's try a slightly more explicit prompt if the first one fails, but we are low on tokens.
        # For now, let's assume the code is mostly correct and try to fix obvious issues if stderr is present.
        # Actually, let's try to re-prompt with the error if we have capacity, but we only have 1 python call left usually?
        # No, 6 python calls. 3 small calls.
        # Let's try one retry with a more constrained prompt if the first code failed.
        
        # Retry prompt
        error_msg = result["stderr"].split('\n')[-1]
        retry_prompt = (
            f"Fix the Python script. The previous attempt failed with error: {error_msg}\n"
            f"Problem:\n{task}\n\n"
            f"Write a corrected, self-contained Python script. "
            f"Print ONLY the final answer to stdout.\n"
            f"Code:\n"
        )
        code2 = env.small(retry_prompt, temperature=0.0, max_tokens=400, system=None)
        
        clean_code2 = code2
        if "```python" in clean_code2:
            clean_code2 = clean_code2.split("```python")[1].split("```")[0].strip()
        elif "```" in clean_code2:
            clean_code2 = clean_code2.split("```")[1].split("```")[0].strip()
            
        result = env.python(clean_code2, stdin="")

    if result["stderr"]:
        # If it still fails, return a fallback or the error string?
        # The instructions say return the answer. If we can't compute, maybe return a best guess?
        # But usually, the code should work. If it doesn't, we might return an empty string or error.
        # Let's return the stderr content to indicate failure, though the evaluator expects an answer.
        # In many cases, if the code fails, the answer is unknown.
        return "Error"
    
    return result["stdout"].strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nInstructions for the new version:\n"
        "1. The small model is weak at mental arithmetic and spelling. ALWAYS use the env.python tool for any task involving calculation, counting, or exact string manipulation.\n"
        "2. In solve(), generate a Python script using env.small that solves the specific task and prints the result.\n"
        "3. The generated script must be robust, handle edge cases, and print ONLY the answer.\n"
        "4. Run the script using env.python.\n"
        "5. If the first run fails, try one retry with a corrected prompt based on the error.\n"
        "6. Ensure the code handles string parsing, math, and logic entirely within the script.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
