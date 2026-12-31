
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
    The small model is bad at math and spelling but good at Python.
    We use a 'Code-Interpreter' loop: 
    1. Ask the small model to write a Python script to solve the task.
    2. Execute the script.
    3. If it fails or looks wrong, try to refine.
    """
    
    system_prompt = (
        "You are a helpful assistant that solves tasks by writing Python code. "
        "The user will provide a task. You must write a Python script that calculates the answer "
        "and prints it to stdout. The script should be self-contained. "
        "Print only the final answer and nothing else."
    )
    
    # Step 1: Generate Python code to solve the task
    prompt = f"{task}\n\nWrite a Python script to solve this. Print only the final answer."
    code_reply = env.small(prompt, system=system_prompt)
    
    # Basic cleanup of the reply to extract code if the model included markdown
    if FENCE in code_reply:
        parts = code_reply.split(FENCE + "python")
        if len(parts) > 1:
            code = parts[1].split(FENCE)[0]
        else:
            code = code_reply
    else:
        code = code_reply

    # Step 2: Run the code
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "").strip()
        
        if stdout:
            return stdout
        if stderr:
            # If there was an error, we can try one more time by feeding the error back
            refine_prompt = f"The previous code failed with error: {stderr}\nCode was:\n{code}\n\nFix the code and print only the final answer."
            refine_reply = env.small(refine_prompt, system=system_prompt)
            if FENCE in refine_reply:
                refine_code = refine_reply.split(FENCE + "python")[-1].split(FENCE)[0]
            else:
                refine_code = refine_reply
            
            res2 = env.python(refine_code)
            return res2.get("stdout", "").strip()
    except Exception:
        pass

    # Fallback: just ask the small model for a direct answer if Python fails
    return env.small(task + "\n\nReply with only the final answer.")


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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
