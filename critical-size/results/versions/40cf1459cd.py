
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
    # 1. Construct a prompt that forces the small model to write Python code.
    # 2. The prompt explicitly instructs the model to perform all logic (math, counting, string processing) inside the Python code.
    # 3. The Python code must print ONLY the final answer, with no extra text, to ensure exact matching.
    # 4. Use the env.python tool to execute the generated code.
    
    prompt = (
        f"You are a Python code generator. Write a complete Python script that solves the following problem.\n"
        f"Problem: {task}\n\n"
        f"Instructions:\n"
        f"1. Perform all calculations, logic, and string processing using Python code.\n"
        f"2. Do not output any explanations, text, or units unless the problem specifically asks for a sentence.\n"
        f"3. If the answer is a number, print the number (integer or float as appropriate, or fraction as 'numerator/denominator').\n"
        f"4. If the answer is a specific string, print exactly that string.\n"
        f"5. If the answer requires a reduced fraction, calculate it and print it as 'a/b'.\n"
        f"6. Ensure the script prints ONLY the answer to stdout.\n\n"
        f"Code:\n"
    )
    
    # Attempt to generate code
    code = env.small(prompt, temperature=0.0, max_tokens=400, system=None)
    
    # Clean up markdown if the model adds it
    if "```python" in code:
        code = code.split("```python")[1].split("```")[0]
    elif "```" in code:
        code = code.split("```")[1].split("```")[0]
    
    # Execute the code
    result = env.python(code, stdin="")
    
    if result["stderr"]:
        # If the first attempt fails, try to extract code again or handle common errors
        # Sometimes the model might output a fraction as a float, or print extra text.
        # We can try to parse the stdout if stderr is empty but the content looks wrong, 
        # but usually we need the code to be correct.
        # Let's try a fallback: if stderr exists, try to fix common syntax errors or re-prompt?
        # Given the constraints (3 calls to small, 6 runs to python), we have some room.
        # However, the prompt is already quite specific. Let's assume the extraction above worked.
        # If it still fails, we might need to try a simpler prompt or different formatting.
        # But for now, let's return the stderr if it fails, or try to parse stdout if it's partial.
        pass
    
    # Extract stdout
    answer = result["stdout"].strip()
    
    # Post-processing: sometimes the model prints the number with extra spaces or newlines.
    # The problem asks for exact match.
    # If the answer is a fraction, ensure it's formatted correctly.
    # If the answer is a number, ensure no trailing decimal if it's an integer.
    # However, the Python code should handle this. 
    # We just return what the Python script printed.
    
    return answer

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
        "3. The Python script must print ONLY the final answer, with no extra text, units, or explanations.\n"
        "4. For fractions, calculate the gcd and print as 'numerator/denominator'.\n"
        "5. For integers, print as an integer (no decimal point).\n"
        "6. For strings, print the exact string.\n"
        "7. Ensure the generated Python code is robust and handles edge cases.\n"
        "8. Do not rely on the small model to calculate numbers or process strings directly in its text output.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
