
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
    The small model is unreliable at mental math, counting, and complex transformations.
    """
    
    # System prompt to force a Python-first mindset.
    system_prompt = (
        "You are a solver that uses Python for all logic, math, counting, and transformations. "
        "If the task requires any calculation, sorting, reversing, or base conversion, "
        "you MUST write a Python script. "
        "The script must print the final answer to stdout and nothing else. "
        "If the task is a simple factual or relationship question, provide the answer directly."
    )

    # Step 1: Ask the small model to either write code or provide a direct answer.
    # We explicitly tell it to use Python for the types of tasks it fails at.
    prompt = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. If this involves math, probability, base conversion, string manipulation, or logic, "
        "write a Python script to solve it. Wrap the code in ```python ... ``` blocks.\n"
        "2. The script must print only the final answer.\n"
        "3. If it's a simple one-word factual answer, just provide the word."
    )
    
    reply = env.small(prompt, system=system_prompt)
    
    if "```python" in reply:
        # Extract the first python block
        code = reply.split("```python")[1].split("```")[0].strip()
        
        # Attempt execution with a retry loop
        for attempt in range(2):
            try:
                res = env.python(code)
                stdout = res.get("stdout", "").strip()
                stderr = res.get("stderr", "").strip()
                
                if stdout and not stderr:
                    return stdout
                
                # Refine if there was an error or no output
                refine_prompt = (
                    f"Task: {task}\n"
                    f"Your previous code: {code}\n"
                    f"Error: {stderr}\n"
                    f"Output: {stdout}\n"
                    "Correct the Python script to print the exact final answer."
                )
                reply = env.small(refine_prompt, system=system_prompt)
                if "```python" in reply:
                    code = reply.split("```python")[1].split("```")[0].strip()
                else:
                    break
            except Exception:
                break

    # Fallback: If no code was produced or code failed, ask for a direct answer.
    # We use a very strict prompt to avoid conversational filler.
    final_prompt = f"Task: {task}\n\nProvide only the final answer. No explanation, no units, no conversational filler."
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
