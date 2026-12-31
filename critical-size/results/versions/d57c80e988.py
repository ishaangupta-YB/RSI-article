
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
    Answer one task. Use the small model to generate a Python script to solve the task,
    then execute it. This handles arithmetic, logic, and string manipulation better than 
    direct LLM generation.
    """
    # Ask the small model to write a Python script that prints the answer.
    prompt = (
        f"Write a Python script to solve this task: {task}\n"
        "The script must print only the final answer to stdout. "
        "Use only the standard library. Keep it concise."
    )
    
    # Attempt 1: Try to solve via code execution
    code = env.small(prompt, temperature=0.0)
    # Clean the code if the model wrapped it in markdown
    if "```python" in code:
        code = code.split("```python")[1].split("```")[0]
    elif "```" in code:
        code = code.split("```")[1].split("```")[0]
    
    try:
        res = env.python(code)
        if res["stderr"]:
            # If there's an error, try to fix it once or fallback
            fix_prompt = f"The code failed with error: {res['stderr']}\nFix this code:\n{code}"
            code = env.small(fix_prompt, temperature=0.0)
            if "```python" in code:
                code = code.split("```python")[1].split("```")[0]
            elif "```" in code:
                code = code.split("```")[1].split("```")[0]
            res = env.python(code)
        
        if res["stdout"]:
            return res["stdout"].strip()
    except Exception:
        pass

    # Fallback: Direct answer if code execution fails or produces no output
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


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
