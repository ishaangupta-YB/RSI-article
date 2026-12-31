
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
    # 1. The small model is unreliable at calculation, spelling, and logic.
    # 2. We MUST construct a Python script that uses the standard library to perform the task.
    # 3. The prompt to the small model must be extremely specific about the algorithmic steps.
    # 4. We handle common task types: Math, Base Conversion, Caesar Cipher, Logic/Counting, String Manipulation.
    # 5. If the task is ambiguous, we ask the model to write a generic solver or we try to parse the task structure ourselves (though we rely on the model for code generation here).
    # 6. We use a system prompt to enforce "Code Only" or "Print Result Only".
    
    # We will try to generate a robust script.
    # To improve reliability, we will explicitly categorize the task in the prompt if possible, 
    # or ask the model to write a script that handles the specific logic described.
    
    prompt = (
        "You are a Python code generator. Write a complete, self-contained Python script that solves the following problem.\n"
        "The script must print ONLY the final answer to stdout. No extra text, no explanations, no markdown.\n"
        "Use only the standard library.\n"
        "The problem is:\n"
        f"{task}\n\n"
        "Write the code now. Ensure you handle all edge cases mentioned in the problem.\n"
        "If the problem involves calculation, DO NOT calculate it in your head; write code to do it.\n"
        "If the problem involves string manipulation (like Caesar cipher), write code to do it.\n"
        "If the problem involves logic (like family relations), write code to model it.\n"
        "Code:\n"
    )
    
    code = env.small(prompt, temperature=0.0, max_tokens=400, system=None)
    
    # Clean up code: remove markdown fences if the model added them
    code = code.strip()
    if code.startswith("```python"):
        code = code.split("```python")[1]
    if code.startswith("```"):
        code = code.split("```")[1]
    if code.endswith("```"):
        code = code.rsplit("```", 1)[0]
    code = code.strip()
    
    # Try to run
    result = env.python(code, stdin="")
    
    if result["stderr"]:
        # If it fails, try a fallback strategy: 
        # Maybe the model hallucinated a library or syntax. 
        # We can try to re-prompt with a simpler constraint or a specific template if we detect the error.
        # But with limited calls, we should try to be more specific in the first prompt.
        # Let's try a "debug" prompt or a simpler version.
        # However, the most common failure is the model not following instructions to print ONLY the answer or using external libs.
        # Let's try to re-prompt with a stricter "print" instruction and error message.
        
        error_msg = result["stderr"].strip()
        # Try to fix common errors by re-prompting with the error
        if "ImportError" in error_msg or "ModuleNotFoundError" in error_msg:
            prompt = (
                f"ERROR: {error_msg}. \n"
                "You used a library that is not available. \n"
                "Rewrite the script using ONLY the Python standard library. \n"
                f"Problem: {task}\n"
                "Print ONLY the answer. \n"
                "Code:\n"
            )
            code = env.small(prompt, temperature=0.0, max_tokens=400, system=None)
            code = code.strip()
            if code.startswith("```python"): code = code.split("```python")[1]
            if code.startswith("```"): code = code.split("```")[1]
            if code.endswith("```"): code = code.rsplit("```", 1)[0]
            code = code.strip()
            result = env.python(code, stdin="")
            
        elif "NameError" in error_msg or "SyntaxError" in error_msg:
            # Try to force a simpler structure
            prompt = (
                f"ERROR: {error_msg}. \n"
                "The code has a syntax or name error. \n"
                "Rewrite the script carefully. \n"
                f"Problem: {task}\n"
                "Print ONLY the answer. \n"
                "Code:\n"
            )
            code = env.small(prompt, temperature=0.0, max_tokens=400, system=None)
            code = code.strip()
            if code.startswith("```python"): code = code.split("```python")[1]
            if code.startswith("```"): code = code.split("```")[1]
            if code.endswith("```"): code = code.rsplit("```", 1)[0]
            code = code.strip()
            result = env.python(code, stdin="")

    if result["stderr"]:
        # If it still fails, return a placeholder or try to extract something from stdout if available
        # But usually we want to fail gracefully or try one last trick.
        # Let's try to parse the task for specific patterns if the model failed.
        # But with 6 runs, we've used 2. We have 4 left.
        # Let's try a "step-by-step" code generation prompt.
        prompt = (
            f"ERROR: {result['stderr']}. \n"
            "This is the last attempt for this task. \n"
            "You must solve this problem using Python code. \n"
            f"Problem: {task}\n"
            "Break down the solution into steps in the code. \n"
            "Print ONLY the final answer. \n"
            "Code:\n"
        )
        code = env.small(prompt, temperature=0.0, max_tokens=400, system=None)
        code = code.strip()
        if code.startswith("```python"): code = code.split("```python")[1]
        if code.startswith("```"): code = code.split("```")[1]
        if code.endswith("```"): code = code.rsplit("```", 1)[0]
        code = code.strip()
        result = env.python(code, stdin="")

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
        "6. Do not rely on the small model to calculate numbers or process strings directly in its text output.\n"
        "7. The prompt to the small model must be very explicit: 'Print ONLY the answer', 'Use standard library only'.\n"
        "8. If the first code generation fails, use the error message to re-prompt with a 'step-by-step' or 'simpler' instruction.\n"
        "9. Handle specific task types (Caesar cipher, base conversion, logic) by explicitly asking the model to implement the algorithm in code.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
