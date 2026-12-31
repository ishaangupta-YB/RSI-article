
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
    Maximize use of env.python to avoid hallucinations in math, logic, and transformations.
    The small model is used primarily as a code generator.
    """
    
    # System prompt to force the small model to be a Python generator for anything non-trivial
    system_prompt = (
        "You are a precise assistant. If a task involves math, logic, string transformations, "
        "cipher decryption, or data processing, you MUST write a Python script to solve it. "
        "The script should print only the final answer to stdout. "
        "If the task is a simple factual or kinship question, answer directly. "
        "Always wrap Python code in ```python ... ``` blocks."
    )

    # Attempt 1: Generate a solution (preferably Python)
    prompt = (
        f"Task: {task}\n\n"
        "Analyze the task. If it requires calculation, logic, or precise transformation, "
        "write a Python script to solve it. Otherwise, provide the direct answer."
    )
    
    reply = env.small(prompt, system=system_prompt)
    
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0].strip()
        try:
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            stderr = res.get("stderr", "").strip()
            
            if stdout and not stderr:
                return stdout
            
            # Attempt 2: Refine code based on error
            refine_prompt = (
                f"Task: {task}\n"
                f"Your previous code:\n{code}\n"
                f"Error: {stderr}\n"
                f"Output: {stdout}\n\n"
                "Correct the Python code to produce the exact expected answer. Print only the result."
            )
            refine_reply = env.small(refine_prompt, system=system_prompt)
            if "```python" in refine_reply:
                refine_code = refine_reply.split("```python")[1].split("```")[0].strip()
                res2 = env.python(refine_code)
                return res2.get("stdout", "").strip()
        except Exception:
            pass

    # Fallback: If no code was generated or it failed, try one more time specifically asking for Python 
    # if the task looks like it needs it, otherwise just get a direct answer.
    if any(keyword in task.lower() for keyword in ["probability", "calculate", "cipher", "hex", "sum", "diff", "result"]):
        force_python_prompt = (
            f"Task: {task}\n\n"
            "Solve this using a Python script. Print only the final answer. "
            "Wrap the code in ```python ... ``` blocks."
        )
        reply2 = env.small(force_python_prompt, system=system_prompt)
        if "```python" in reply2:
            code2 = reply2.split("```python")[1].split("```")[0].strip()
            res3 = env.python(code2)
            return res3.get("stdout", "").strip()

    # Final Fallback: Direct answer
    final_prompt = f"Task: {task}\n\nProvide only the final answer. No explanation."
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
