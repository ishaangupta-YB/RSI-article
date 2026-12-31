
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
    # 1. Analyze the task type.
    # 2. If it's a math/logic problem requiring precision, generate Python code to compute it.
    # 3. If it's a string manipulation or simple logic, generate Python code.
    # 4. If it's a simple lookup or spelling, generate Python code.
    # 5. The small model is unreliable at mental math and spelling, so we MUST use the python tool for anything requiring calculation or exact string processing.
    
    # Prompt the small model to generate a Python script that solves the specific task.
    prompt = (
        f"Write a Python script that solves the following problem. The script should print the answer to stdout.\n"
        f"Problem:\n{task}\n\n"
        f"Important: The script must be self-contained. Do not use any external libraries. "
        f"Use the standard library only. Ensure the output is exactly the answer (string or number).\n"
        f"Code:\n"
    )
    
    code = env.small(prompt, temperature=0.0, max_tokens=400, system=None)
    
    # Clean up the code to ensure it's valid
    # The small model might add markdown or extra text. We try to extract just the code if possible, 
    # but usually we can just run it and catch errors. 
    # However, the environment expects a specific format. Let's try to run the code directly.
    # If the small model output is messy, we might need to parse it, but for 400 tokens, it's often clean enough 
    # if we prompt correctly.
    
    # Let's try to run the generated code.
    result = env.python(code, stdin="")
    
    if result["stderr"]:
        # If there's an error, try to fix common issues or ask for a simpler solution.
        # But we are limited to 1 python call per task usually? No, 6 runs per task.
        # Let's try to construct a robust prompt if the first one fails.
        # For now, let's assume the prompt was good enough or try a fallback.
        # Actually, let's try to strip markdown if present.
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0]
        elif "```" in code:
            code = code.split("```")[1].split("```")[0]
        
        result = env.python(code, stdin="")

    if result["stderr"]:
        # If it still fails, we might need to try a different approach, but let's try to parse stdout first.
        # If stdout is empty, it failed.
        return "Error in execution"
    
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
        "3. Run the script using env.python.\n"
        "4. Return the stdout from the python execution.\n"
        "5. Ensure the generated Python code is robust and handles edge cases.\n"
        "6. Do not rely on the small model to calculate numbers or process strings directly in its text output.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
