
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
    Improved solve strategy:
    1. Use a high-quality system prompt for the small model to generate a robust Python script.
    2. Implement a retry loop: if the code fails or produces no output, ask the small model to fix it.
    3. Use a fallback direct answer if Python fails.
    """
    system_prompt = (
        "You are an expert Python programmer. Solve the user's task by writing a Python script. "
        "The script must print the final answer to stdout and nothing else. "
        "Use the standard library. Be precise with math and logic. "
        "If the answer is a fraction, print it as 'a/b'. If it's a string, print it exactly."
    )
    
    user_prompt = (
        f"TASK: {task}\n\n"
        "Write a Python script to solve this. Print only the final answer."
    )
    
    # Attempt 1: Generate and run code
    code_reply = env.small(user_prompt, system=system_prompt, temperature=0.0)
    
    def clean_code(text):
        if "```python" in text:
            return text.split("```python")[1].split("```")[0]
        if "```" in text:
            return text.split("```")[1].split("```")[0]
        return text

    code = clean_code(code_reply)
    
    for attempt in range(2): # Try up to 2 Python executions
        try:
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            stderr = res.get("stderr", "")
            
            if stdout and not stderr:
                return stdout
            
            # If it failed, ask the model to fix it using the error
            fix_prompt = (
                f"The previous code failed or produced no output.\n"
                f"CODE:\n{code}\n\n"
                f"ERROR:\n{stderr}\n\n"
                f"OUTPUT:\n{stdout}\n\n"
                "Please provide the corrected Python script. Print only the code."
            )
            code = clean_code(env.small(fix_prompt, system=system_prompt, temperature=0.0))
        except Exception:
            break

    # Final Fallback: Direct answer
    return env.small(task + "\n\nProvide only the final answer.", temperature=0.0).strip()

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
