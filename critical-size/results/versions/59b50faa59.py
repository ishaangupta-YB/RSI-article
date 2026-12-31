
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
    Solve a task by aggressively delegating logic, math, and string manipulation to Python.
    The small model is used as a code generator rather than a reasoner.
    """
    
    # System prompt to force the small model to think in terms of Python scripts
    system_prompt = (
        "You are a Python expert. For every task, write a Python script that computes the "
        "exact answer and prints it to stdout. Avoid mental math or manual string manipulation. "
        "If the task is a simple text response, the script should simply print that text. "
        "Ensure the output is exactly the required answer with no extra text."
    )

    # We explicitly tell the model to use Python for everything to avoid hallucinations
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print ONLY the final answer. "
        "Example for math: print(5 * 10 + 2 * 4)\n"
        "Example for string reversal: print(', '.join(['NOTICE', 'you', 'of', 'like']))\n"
        "Wrap your code in ```python ... ``` blocks."
    )
    
    reply = env.small(prompt, system=system_prompt)
    
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0].strip()
        
        # Try to execute the code
        try:
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            stderr = res.get("stderr", "").strip()
            
            if stdout and not stderr:
                return stdout
            
            # Refinement loop if code failed or produced no output
            refine_prompt = (
                f"The Python code failed or produced no output.\n"
                f"Task: {task}\n"
                f"Code: {code}\n"
                f"Error: {stderr}\n"
                "Correct the code to print ONLY the final answer."
            )
            refine_reply = env.small(refine_prompt, system=system_prompt)
            if "```python" in refine_reply:
                refine_code = refine_reply.split("```python")[1].split("```")[0].strip()
                res2 = env.python(refine_code)
                return res2.get("stdout", "").strip()
        except Exception:
            pass

    # Final fallback: If no code was generated or code failed twice, 
    # try a direct answer but keep it extremely brief.
    return env.small(f"Task: {task}\nProvide only the final answer. No explanation.", system="Be precise.")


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
