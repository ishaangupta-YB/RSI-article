
"""Version 1. Improved solve() to use Python execution for complex tasks."""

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
    Uses a multi-step reasoning process:
    1. Ask the small model to write a Python script to solve the task.
    2. Run the script using env.python.
    3. If it fails or produces weird output, try to fix it.
    4. If it's a simple question, just ask the model.
    """
    
    # Strategy 1: Try to solve via Python code generation
    # We ask the small model to write a script that prints ONLY the final answer.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should print ONLY the final answer to stdout. "
        "Do not include any explanations or extra text. "
        "Use only the standard library. "
        "If the answer is a number, print it. If it's a string, print it.\n"
        "Return only the code block starting with ```python"
    )
    
    code_reply = env.small(prompt, temperature=0.0)
    
    # Attempt to extract and run code
    try:
        # Basic extraction if the small model doesn't use perfect fences
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
            
        # Try running the code up to 3 times to allow for self-correction if needed
        # But since solve() only gets 3 small calls, we use them for reasoning/code gen.
        # We have 6 python calls total.
        for _ in range(3):
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Check if the stdout looks like a valid answer (not a massive wall of 1s)
                    # If it's an absurdly long string of a single character, it might be a failure
                    if len(stdout) < 500:
                        return stdout
            
            # If it failed, try to ask the small model to fix the code
            fix_prompt = f"The following Python code failed or gave wrong output:\n{code}\nError: {res['stderr']}\nOutput: {res['stdout']}\nFix the code to solve the original task: {task}. Return only the corrected code in a ```python block."
            code_reply = env.small(fix_prompt, temperature=0.0)
            if "```python" in code_reply:
                code = code_reply.split("```python")[1].split("```")[0].strip()
            else:
                code = code_reply.strip()
    except Exception:
        pass

    # Strategy 2: Fallback to direct answer if code generation fails
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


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
        + "\n\nImprove the 'solve' function. Currently, it tries to use Python code to solve tasks. "
        "Make the code generation more robust, handle edge cases (like math or base conversion), "
        "and ensure the small model's output is parsed correctly. "
        "The goal is to maximize the score on unseen tasks.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
