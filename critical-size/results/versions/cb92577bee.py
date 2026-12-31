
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
    Solve a task using a multi-step approach:
    1. Use the small model to decide if the task is better solved via Python or direct reasoning.
    2. If Python, generate, run, and refine.
    3. If direct, ask the small model for the answer.
    4. Use a final verification step if tokens allow.
    """
    
    # System prompt for the small model to act as a dispatcher/coder
    system_prompt = (
        "You are an expert problem solver. For each task, determine if it requires precise calculation, "
        "data manipulation, or logic that can be implemented in Python. "
        "If it does, write a Python script that prints ONLY the final answer to stdout. "
        "If it is a simple linguistic or common-sense question, provide the answer directly. "
        "Always be concise."
    )

    # Step 1: Attempt to solve via Python first, as the small model is unreliable at math/spelling
    # We prompt the model to output a Python script if possible.
    prompt = (
        f"Task: {task}\n\n"
        "If this task can be solved with a Python script (e.g., math, base conversion, list manipulation, probability), "
        "write the script. Otherwise, provide the direct answer. "
        "If writing code, wrap it in ```python ... ``` blocks."
    )
    
    reply = env.small(prompt, system=system_prompt)
    
    # Check if the model provided code
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0].strip()
        
        # Execute the code
        try:
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            stderr = res.get("stderr", "").strip()
            
            if stdout and not stderr:
                return stdout
            
            # If it failed, try one refinement loop
            refine_prompt = (
                f"The previous Python code failed.\nTask: {task}\nCode: {code}\nError: {stderr}\n"
                "Please provide a corrected Python script that prints only the final answer."
            )
            refine_reply = env.small(refine_prompt, system=system_prompt)
            if "```python" in refine_reply:
                refine_code = refine_reply.split("```python")[1].split("```")[0].strip()
                res2 = env.python(refine_code)
                return res2.get("stdout", "").strip()
        except Exception:
            pass

    # Fallback: Direct answer from small model
    # We ask it to be very specific to avoid conversational filler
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
