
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
    Answer one task. Use a Python-centric approach:
    1. Ask the small model to write a Python script to solve the task.
    2. Execute the script.
    3. If it fails or looks wrong, try a fallback or a second attempt.
    """
    # Prompt the small model to generate a Python script.
    # We ask for the script to print only the final answer.
    prompt = (
        "Write a Python script to solve the following task. "
        "The script should print only the final answer to stdout.\n\n"
        f"TASK: {task}\n\n"
        "Ensure the output is exactly the answer required."
    )
    
    code = env.small(prompt, temperature=0.0)
    
    # Clean the code if the model wrapped it in markdown
    if "```python" in code:
        code = code.split("```python")[1].split("```")[0]
    elif "```" in code:
        code = code.split("```")[1].split("```")[0]
    
    try:
        res = env.python(code)
        stdout = res.get("stdout", "").strip()
        stderr = res.get("stderr", "")
        
        if stdout and not stderr:
            return stdout
    except Exception:
        pass

    # Fallback: If Python failed or produced nothing, try a direct answer.
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The current strategy is to have the small model write Python code and execute it. "
        "Improve this general method to handle a wider variety of tasks and be more robust (e.g., better prompt engineering for the small model, error handling, or multiple attempts).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
