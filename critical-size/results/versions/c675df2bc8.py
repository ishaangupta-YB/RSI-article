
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
    # 1. Use the small model to write a complete Python script that solves the task.
    # 2. The prompt must be extremely explicit about the logic, especially for math/logic tasks.
    # 3. We ask the model to use Python's arithmetic capabilities (which are exact) rather than doing math in text.
    # 4. We ensure the code prints ONLY the answer.
    
    prompt = (
        "Write a complete Python script to solve the following problem. "
        "Do not use external libraries. Use Python's built-in arbitrary precision integers if needed. "
        "Perform all calculations inside the script using Python code. "
        "Print ONLY the final answer to stdout. Do not print any explanations, debug info, or extra text. "
        "If the answer is a number, print it. If it's a string, print it. "
        "Problem:\n" + task + "\n\n"
        "Code:"
    )
    
    # Generate code
    code_reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract code
    code = code_reply
    if FENCE + "python" in code:
        try:
            start = code.find(FENCE + "python")
            end_start = code.find(FENCE, start + len(FENCE + "python"))
            if end_start != -1:
                code = code[start + len(FENCE + "python"):end_start].strip()
            else:
                code = code[start + len(FENCE + "python"):].strip()
        except:
            pass
            
    # Run the code
    try:
        result = env.python(code, stdin="")
        if result["stderr"]:
            # If there is an error, try to parse the error or return a fallback
            # Sometimes the error message contains the answer or hints, but often it's just a crash.
            # We'll try to see if stdout has anything.
            if result["stdout"].strip():
                return result["stdout"].strip()
            # If stderr is present and no stdout, we might try a simpler fallback or return the error string?
            # The instructions say return the answer. If code fails, we can't really guess.
            # However, sometimes the model outputs the answer in a comment or partially.
            # Let's try to strip the error and see if we can salvage.
            # But for now, let's just return a specific failure marker if we can't.
            # Actually, let's try to run a "sanity check" code if the first fails? 
            # No, we only have 6 runs.
            # Let's return the error message as a string? No, that's not the answer.
            # Let's try to re-prompt the small model with the error?
            # "You are a Python coding assistant. Write a complete Python script to solve the following problem. "
            # "Do not use external libraries. Use Python's built-in arbitrary precision integers if needed. "
            # "Perform all calculations inside the script using Python code. "
            # "Print ONLY the final answer to stdout. Do not print any explanations, debug info, or extra text. "
            # "Problem:\n" + task + "\n\n"
            # "Error from previous attempt: " + result["stderr"] + "\n\n"
            # "Code:"
            # This might be too risky with token limits.
            # Let's just return the stderr content if it looks like an answer? No.
            # Let's try to fix common issues: maybe the model forgot to print?
            # If stderr is "NameError" or "SyntaxError", we might try to infer.
            # But for now, we'll just return the stderr as a fallback to indicate failure, 
            # or try to parse the last line if it looks like a number.
            return "ERROR: " + result["stderr"]
        return result["stdout"].strip()
    except Exception as e:
        return "ERROR: " + str(e)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Analyze the errors to improve the prompt
    # Common errors:
    # 1. Math errors (doing it in head instead of code) -> Emphasize Python code for math.
    # 2. Format errors (extra text, wrong base format) -> Emphasize strict output format.
    # 3. Logic errors -> Emphasize step-by-step logic in code.
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS OF ERRORS:\n"
        "- The model often tries to do math or logic in its text response instead of writing Python code to compute it.\n"
        "- The model often outputs extra text (explanations, 'Here is the code', etc.) instead of just the answer.\n"
        "- The model sometimes fails on base conversion or large number arithmetic.\n\n"
        "INSTRUCTIONS FOR REWRITE:\n"
        "1. In solve(), prompt the small model to write a COMPLETE Python script that solves the problem.\n"
        "2. The prompt must explicitly say: 'Do all calculations using Python code. Do not calculate the answer in your head.'\n"
        "3. The prompt must explicitly say: 'Print ONLY the final answer to stdout. Do not print any explanations.'\n"
        "4. For base conversion tasks, ensure the code handles base conversion correctly (e.g., int(s, base)).\n"
        "5. For probability/logic tasks, ensure the code simulates or calculates exactly.\n"
        "6. Ensure the code handles edge cases and large numbers (Python handles this natively).\n"
        "7. The extract() function should robustly extract the code block.\n"
        "8. The improve() function should continue to work as before.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
