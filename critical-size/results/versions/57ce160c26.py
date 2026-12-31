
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
    Solve a task by forcing the small model to generate Python code for almost everything.
    The small model is unreliable at mental math, counting, and string manipulation,
    but good at writing Python.
    """
    
    # System prompt to force the model to use Python for logic/math/transformations.
    system_prompt = (
        "You are a Python expert. For any task involving math, counting, string manipulation, "
        "logic, or formatting, you MUST write a Python script to solve it. "
        "The script should print the final answer to stdout. "
        "If the task is a simple factual question that requires no computation, "
        "you may provide the answer directly, but Python is preferred for accuracy."
    )

    # Initial attempt: Ask for a Python script.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print the final answer to stdout. "
        "Wrap the code in ```python ... ``` blocks. If the answer is a string, ensure it is printed exactly as required."
    )
    
    reply = env.small(prompt, system=system_prompt)
    
    # Extract and run Python code
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0].strip()
        
        # Try to execute the code. We allow up to 3 attempts to fix errors.
        for attempt in range(3):
            try:
                res = env.python(code)
                stdout = res.get("stdout", "").strip()
                stderr = res.get("stderr", "").strip()
                
                if stdout and not stderr:
                    return stdout
                
                # If there's a runtime error or no output, ask for a fix
                error_msg = stderr if stderr else "No output was produced."
                refine_prompt = (
                    f"Task: {task}\n"
                    f"Your previous code:\n```python\n{code}\n```\n"
                    f"Error/Issue: {error_msg}\n"
                    "Please provide a corrected Python script that prints only the final answer."
                )
                reply = env.small(refine_prompt, system=system_prompt)
                if "```python" in reply:
                    code = reply.split("```python")[1].split("```")[0].strip()
                else:
                    break # Model stopped providing code
            except Exception:
                break

    # Fallback: If no code was provided or it failed repeatedly, ask for a direct answer.
    # We use a different system prompt to ensure no conversational filler.
    final_prompt = f"Task: {task}\n\nProvide ONLY the final answer. No explanation, no preamble."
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
