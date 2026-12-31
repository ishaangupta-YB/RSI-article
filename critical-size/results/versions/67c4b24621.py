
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
    Answer one task. 
    To improve accuracy, we use a 'Code-First' approach:
    1. Ask the small model to write a Python script that solves the task.
    2. Execute the script using env.python.
    3. If it fails or looks wrong, fallback to a direct answer.
    """
    # Step 1: Try to solve via a Python script for accuracy in logic/math/manipulation
    prompt_code = (
        "Solve the following task by writing a Python script. "
        "The script must print the final answer to stdout. "
        "Keep it concise. Do not explain, just provide the code.\n\n"
        f"TASK: {task}"
    )
    
    code_res = env.small(prompt_code, temperature=0.0)
    
    # Clean code blocks if the model included them
    if "```python" in code_res:
        code = code_res.split("```python")[1].split("```")[0]
    elif "```" in code_res:
        code = code_res.split("```")[1].split("```")[0]
    else:
        code = code_res

    try:
        # Execute the generated code
        exec_res = env.python(code)
        stdout = exec_res.get("stdout", "").strip()
        stderr = exec_res.get("stderr", "").strip()
        
        if stdout and not stderr:
            return stdout
    except Exception:
        pass

    # Step 2: Fallback to direct answer if code failed or produced no output
    prompt_direct = (
        "Solve the following task. Provide only the final answer. "
        "Be precise and double-check your logic.\n\n"
        f"TASK: {task}"
    )
    return env.small(prompt_direct, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "The current version uses a 'Code-First' approach (trying to write and run Python code via env.python). "
        "Analyze why it failed the following cases and improve the general strategy.\n\n"
        "The next version of you will be tested on kinds of tasks you have not seen.\n"
        "You may also change improve(). Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
