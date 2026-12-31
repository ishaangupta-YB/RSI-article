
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
    1. Use a highly prescriptive system prompt to force the small model to write Python for everything.
    2. Implement a robust 'code-execute-fix' loop.
    3. Ensure the Python script handles common pitfalls (e.g., integer division, base conversion).
    4. Use a final fallback for non-computational tasks.
    """
    
    system_prompt = (
        "You are a precise Python programmer. Solve the task by writing a Python script. "
        "The script must print ONLY the final answer to stdout.\n"
        "Requirements:\n"
        "- For math/counting: Use integers. Avoid floating point for counts.\n"
        "- For base conversion: Use int(string, base) and custom functions for target bases > 10.\n"
        "- For ciphers: Implement the logic in Python (e.g., Caesar shift).\n"
        "- For probabilities: Use the 'fractions' module for reduced fractions.\n"
        "- No explanations, no markdown in the script's output. Just the answer."
    )
    
    user_prompt = (
        f"TASK: {task}\n\n"
        "Write a Python script to solve this. Print only the result."
    )
    
    def clean_code(text):
        if "```python" in text:
            return text.split("```python")[1].split("```")[0]
        if "```" in text:
            return text.split("```")[1].split("```")[0]
        return text.strip()

    # Attempt 1: Generate code
    code_reply = env.small(user_prompt, system=system_prompt, temperature=0.0)
    code = clean_code(code_reply)
    
    # Execution and Error Recovery Loop
    # We have up to 6 runs per task.
    for attempt in range(5): 
        res = env.python(code)
        stdout = res.get("stdout", "").strip()
        stderr = res.get("stderr", "").strip()
        
        if stdout and not stderr:
            # Basic sanity check: if it's a number but formatted as float (e.g. 220000.0) 
            # when the task looks like it needs an int, we try to clean it.
            if "." in stdout:
                try:
                    if float(stdout) == int(float(stdout)):
                        return str(int(float(stdout)))
                except: pass
            return stdout
        
        # If we are here, either stderr exists or stdout is empty.
        # Ask the model to fix the code based on the error.
        fix_prompt = (
            f"The previous Python code failed.\n"
            f"CODE:\n{code}\n"
            f"STDOUT: {stdout}\n"
            f"STDERR: {stderr}\n\n"
            "Fix the code. Ensure the output is exactly the answer requested. Print ONLY the code block."
        )
        code = clean_code(env.small(fix_prompt, system=system_prompt, temperature=0.0))

    # Final Fallback: Direct answer for tasks where Python might be overkill
    fallback_prompt = (
        f"TASK: {task}\n\n"
        "Provide only the final answer. No explanation. If it's a number, provide only the number."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The strategy is to use the small model to write Python code. "
        "To improve, consider:\n"
        "1. Better system prompts for the small model (e.g., specifying output formats like fractions).\n"
        "2. Better error recovery (using stderr to prompt the model for a fix).\n"
        "3. Handling specific failure modes (e.g., Caesar ciphers, probability, logic puzzles).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
