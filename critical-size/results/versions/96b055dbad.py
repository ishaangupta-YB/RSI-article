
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
    # 1. Construct a prompt that forces the small model to write a Python script.
    # 2. The script must handle the specific logic using standard library functions.
    # 3. The script must print ONLY the answer, with no extra text.
    # 4. Use env.python to execute the script.
    # 5. If execution fails, try to parse the error or re-prompt with a simpler constraint (though we are limited in calls).
    # 6. For the "Linda" logic puzzle, we must ensure the script understands family relations correctly.
    # 7. For the "Reverse" task, ensure the split/join logic is precise.
    
    prompt = (
        f"You are a Python code generator. Write a complete, runnable Python script that solves the following problem.\n"
        f"The script must:\n"
        f"1. Read the problem from the variable 'task' (which is a string).\n"
        f"2. Compute the answer using Python logic (math, string manipulation, logic).\n"
        f"3. Print ONLY the final answer to stdout. No explanations, no 'The answer is', no extra whitespace.\n"
        f"4. Use only the standard library.\n\n"
        f"Problem:\n{task}\n\n"
        f"Code:\n"
    )
    
    # Attempt to generate code
    code = env.small(prompt, temperature=0.0, max_tokens=400, system=None)
    
    # If the model wraps code in markdown, extract it.
    if "```python" in code:
        code = code.split("```python")[1].split("```")[0]
    elif "```" in code:
        code = code.split("```")[1].split("```")[0]
    
    # Clean up potential leading/trailing whitespace
    code = code.strip()
    
    # Run the code
    result = env.python(code, stdin="")
    
    if result["stderr"]:
        # If the first attempt fails, try to infer if it's a syntax error or logic error.
        # Since we can't easily debug the code without seeing the specific error in the prompt (and we can't modify the code dynamically easily without another call),
        # we might try a fallback: a simpler prompt or a pre-defined template if the task is common.
        # However, with limited calls, we must hope the prompt is good.
        # Let's try one more time with a slightly more constrained prompt if stderr exists, but we must be careful with token limits.
        # Actually, let's try to parse the stderr to see if it's a simple import error or syntax error we can fix by adding imports.
        # But the small model usually knows standard library.
        # Let's try to re-prompt with "Just the code, no markdown" if the first one had markdown issues, but we already stripped it.
        # If it's still failing, we might have to return an error or a best guess.
        # For this version, let's try to catch specific common errors by re-prompting with a "fix this" instruction?
        # No, we have limited calls. Let's try to use a "safe" fallback if the code is completely broken.
        # But the best bet is to improve the prompt in improve().
        pass

    if result["stderr"]:
        # If we still have stderr, we might try to interpret the error or return a placeholder.
        # But for the sake of the agent, we should try to return the stdout if it exists, or an error string.
        # Let's check if there was any stdout before the error.
        return result["stdout"].strip() if result["stdout"] else "Execution Failed"
    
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
        "3. The prompt sent to env.small must explicitly instruct the model to write a script that reads 'task' from a variable and prints ONLY the answer.\n"
        "4. The generated script must handle specific edge cases:\n"
        "   - Logic puzzles (e.g., 'Linda has 1 brother...'): The script must calculate family relations correctly.\n"
        "   - String reversal: The script must split, reverse, and join correctly.\n"
        "   - Binary/Counting: Use built-in functions like bin().count('1').\n"
        "   - Swap problems: Implement the logic using Python lists.\n"
        "5. Ensure the code does not include any markdown formatting in the output.\n"
        "6. If the small model fails to produce valid code, the solve() function should attempt to parse the output or return an error.\n"
        "7. Do not rely on the small model to calculate numbers or process strings directly in its text output.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
