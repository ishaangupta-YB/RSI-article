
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
    1. Stronger system prompt enforcing exact output formats (fractions, one-word answers).
    2. Robust Python code generation with a focus on accuracy for math/logic.
    3. Error recovery loop that feeds stderr back to the small model.
    4. Fallback to direct answering for simple linguistic tasks.
    """
    system_prompt = (
        "You are an expert Python programmer. Solve the task by writing a Python script. "
        "The script must print ONLY the final answer to stdout. "
        "Important Guidelines:\n"
        "- For probabilities/odds, always use reduced fractions (e.g., '31/120') using the fractions module.\n"
        "- For string manipulation or logic puzzles, ensure the output matches the requested format exactly.\n"
        "- Do not include any explanations or markdown in the output of the script.\n"
        "- Use the standard library only."
    )
    
    user_prompt = (
        f"TASK: {task}\n\n"
        "Write a Python script to solve this. The script should calculate the result and print only the final answer."
    )
    
    def clean_code(text):
        if "```python" in text:
            return text.split("```python")[1].split("```")[0]
        if "```" in text:
            return text.split("```")[1].split("```")[0]
        return text

    # Attempt 1: Generate code
    code_reply = env.small(user_prompt, system=system_prompt, temperature=0.0)
    code = clean_code(code_reply)
    
    # Retry loop for Python execution
    for attempt in range(3): 
        try:
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            stderr = res.get("stderr", "")
            
            # If it ran successfully and produced output, we return it
            if stdout and not stderr:
                return stdout
            
            # If there's an error or no output, ask for a fix
            fix_prompt = (
                f"The previous code failed or produced no output.\n"
                f"CODE:\n{code}\n\n"
                f"ERROR:\n{stderr}\n"
                f"STDOUT:\n{stdout}\n\n"
                "Please provide the corrected Python script. Print ONLY the code block."
            )
            code = clean_code(env.small(fix_prompt, system=system_prompt, temperature=0.0))
        except Exception as e:
            # This handles unexpected crashes in the agent's logic
            break

    # Final Fallback: Direct answer for tasks where Python might be overkill or fail (e.g. simple logic/language)
    fallback_prompt = (
        f"TASK: {task}\n\n"
        "Provide only the final answer. If it is a fraction, reduce it. If it is a one-word answer, provide only that word."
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
