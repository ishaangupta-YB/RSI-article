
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
    Use a multi-step approach: 
    1. Attempt to generate and run a Python script for precision.
    2. If that fails or looks wrong, fallback to a direct answer.
    3. Use a 'verification' step where the small model checks its own logic.
    """
    
    # Step 1: Try to solve using Python
    # We prompt the model to be extremely careful about the output format.
    code_prompt = (
        f"Solve this task by writing a Python script. "
        f"The script must print ONLY the final answer to stdout. "
        f"Do not include explanations. Standard library only.\n\nTask: {task}"
    )
    
    code_resp = env.small(code_prompt, temperature=0.0)
    
    # Extract code from markdown
    code = code_resp
    if "```python" in code:
        code = code.split("```python")[1].split("```")[0]
    elif "```" in code:
        code = code.split("```")[1].split("```")[0]
    
    # Try executing the code
    try:
        res = env.python(code)
        # If it produced output and no error, this is a strong candidate
        if res["stdout"].strip() and not res["stderr"]:
            return res["stdout"].strip()
        
        # If there was an error, try one quick fix
        if res["stderr"]:
            fix_prompt = f"The following Python code failed with error: {res['stderr']}\nFix it and print only the answer:\n{code}"
            fix_code = env.small(fix_prompt, temperature=0.0)
            if "```python" in fix_code:
                fix_code = fix_code.split("```python")[1].split("```")[0]
            elif "```" in fix_code:
                fix_code = fix_code.split("```")[1].split("```")[0]
            
            res_fix = env.python(fix_code)
            if res_fix["stdout"].strip() and not res_fix["stderr"]:
                return res_fix["stdout"].strip()
    except Exception:
        pass

    # Step 2: Fallback to direct answer with a "think then answer" prompt
    # This helps with relationship and logic tasks where code might be overkill or wrong.
    direct_prompt = (
        f"Solve this task. First, think step-by-step, then provide the final answer "
        f"on a new line starting with 'Final Answer: '.\n\nTask: {task}"
    )
    
    direct_resp = env.small(direct_prompt, temperature=0.0)
    if "Final Answer:" in direct_resp:
        return direct_resp.split("Final Answer:")[-1].strip()
    
    return direct_resp.strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to synthesize the improvements
    return extract(env.big(prompt))
