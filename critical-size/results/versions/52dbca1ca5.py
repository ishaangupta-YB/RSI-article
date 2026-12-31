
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
    Solve a task by aggressively offloading logic, math, and transformations to Python.
    The small model is used primarily as a code generator.
    """
    
    # System prompt to force the small model to think in Python for almost everything.
    system_prompt = (
        "You are a Python expert. Your goal is to solve the user's task by writing a Python script. "
        "Even for simple logic, counting, or string manipulation, Python is safer than mental calculation. "
        "The script must print the final answer to stdout and nothing else. "
        "If the task is a purely linguistic question (e.g., 'What is the capital of France?'), "
        "you may provide the answer directly, but for any reasoning, math, or formatting, use Python."
    )

    # Initial prompt to get a Python solution
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. Use the standard library. "
        "Print only the final result. Wrap the code in ```python ... ``` blocks."
    )
    
    reply = env.small(prompt, system=system_prompt)
    
    # Extract and run code
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0].strip()
        
        # Try running the code up to 3 times with refinement on error
        for attempt in range(3):
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            stderr = res.get("stderr", "").strip()
            
            if stdout and not stderr:
                return stdout
            
            # If it failed or produced no output, ask for a fix
            refine_prompt = (
                f"Task: {task}\n"
                f"Your previous code:\n{code}\n"
                f"Error/Output: {stderr if stderr else 'No output produced'}\n"
                "Fix the code and print only the final answer. Wrap in ```python ... ``` blocks."
            )
            reply = env.small(refine_prompt, system=system_prompt)
            if "```python" in reply:
                code = reply.split("```python")[1].split("```")[0].strip()
            else:
                break
        
        # If Python loop fails, return the last stdout if available
        if stdout: return stdout

    # Final fallback: If no code was generated or all failed, ask for a direct answer
    # but instruct the model to be extremely careful.
    final_prompt = f"Task: {task}\n\nProvide only the final answer. No explanation. Be precise."
    return env.small(final_prompt, system="You are a precise assistant. Give only the final result.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The small model is weak at math/spelling but good at Python. The solve() function should maximize the use of env.python "
        "for any task involving logic, math, or transformations to avoid the small model's hallucinations.\n"
        "Improve the general method to handle diverse tasks (reasoning, coding, formatting).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
