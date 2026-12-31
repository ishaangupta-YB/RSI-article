
"""Version 1: Improved solve() using a Python-based verification and reasoning loop."""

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
    Answer one task. Uses a Python-based reasoning loop to overcome 
    the weaknesses of the small model (arithmetic, spelling, logic).
    """
    
    # Strategy: 
    # 1. Ask small model to write a Python script that solves the task.
    # 2. Run the script.
    # 3. If it fails or is unsure, try to refine the script.
    # 4. If it's a simple question, try to get a direct answer.
    
    system_prompt = (
        "You are a helpful assistant that solves tasks by writing Python code. "
        "When given a task, write a Python script that calculates the exact answer. "
        "Print the final answer using print(). "
        "Only output the code block starting with ```python."
    )

    # Attempt 1: Direct Python Solution
    prompt = f"Task: {task}\n\nWrite a Python script to find the answer. Print only the result."
    res = env.small(prompt, system=system_prompt)
    
    # Try to extract code from the small model's response
    code = ""
    if "```python" in res:
        code = res.split("```python")[1].split("```")[0].strip()
    else:
        code = res.strip()

    # If the small model didn't provide code, try a direct answer attempt
    if "def " not in code and "import " not in code and len(code) < 500:
        # Fallback to direct answer if it looks like it just answered
        # But we'll try to wrap it in a way that we can verify if possible
        # For now, let's just try the direct answer approach
        direct = env.small(task + "\n\nReply with only the final answer.", max_tokens=100)
        return direct

    # Attempt to run the code
    for _ in range(3):
        try:
            run_res = env.python(code)
            if run_res["stderr"] == "":
                stdout = run_res["stdout"].strip()
                if stdout:
                    return stdout
            
            # If it failed, ask for a fix
            prompt = f"The following code failed or produced no output:\n{code}\n\nError: {run_res['stderr']}\n\nFix the code to solve the task: {task}. Return only the code block."
            res = env.small(prompt, system=system_prompt)
            if "```python" in res:
                code = res.split("```python")[1].split("```")[0].strip()
            else:
                code = res.strip()
        except Exception:
            break

    # Final fallback: ask the small model for a direct answer if code failed
    return env.small(task + "\n\nReply with only the final answer.", max_tokens=100)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function. Current strategy is using Python to solve tasks. "
        "Consider better error handling, better parsing of the small model's output, "
        "or different prompting strategies for different task types (e.g., math vs spelling)."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
