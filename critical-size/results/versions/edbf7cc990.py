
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
    Solve a task by forcing the small model to use Python for almost everything.
    The small model is unreliable at mental math, counting, and transformations.
    """
    
    # We force the model to write a Python script that solves the task programmatically.
    # This avoids hallucinations in math, spelling, and logic.
    system_prompt = (
        "You are a Python expert. Solve the user's task by writing a Python script. "
        "The script must print the final answer to stdout and nothing else. "
        "For logic puzzles, represent the state in code. For transformations, use string methods. "
        "For math, use arithmetic. Do not explain; just provide the code in a ```python block."
    )

    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. Ensure the output is exactly the required answer."
    )
    
    reply = env.small(prompt, system=system_prompt)
    
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0].strip()
        
        # Execution loop: try to run, if it fails, try to fix it once.
        for attempt in range(2):
            try:
                res = env.python(code)
                stdout = res.get("stdout", "").strip()
                stderr = res.get("stderr", "").strip()
                
                if stdout and not stderr:
                    return stdout
                
                # If there was an error or no output, ask for a fix
                error_msg = stderr if stderr else "No output was produced."
                fix_prompt = (
                    f"The previous code failed.\nTask: {task}\nCode:\n{code}\nError: {error_msg}\n"
                    "Provide a corrected Python script that prints only the final answer."
                )
                reply = env.small(fix_prompt, system=system_prompt)
                if "```python" in reply:
                    code = reply.split("```python")[1].split("```")[0].strip()
                else:
                    break
            except Exception:
                break

    # Final fallback: if Python failed or wasn't generated, try a direct answer
    return env.small(f"Task: {task}\nProvide only the final answer. No explanation.", system="You are a precise assistant.")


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
