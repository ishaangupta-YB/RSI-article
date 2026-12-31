
"""Version 1. Improved solve() by using a Python-based verification loop to handle reasoning, arithmetic, and string manipulation tasks."""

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
    Uses a multi-step approach:
    1. Attempt to generate a Python script that solves the task.
    2. Run the script to verify the answer.
    3. If it fails, try to reason or refine the script.
    """
    
    # Strategy: Most difficult tasks (math, counting, logic, spelling) are best solved by writing code.
    # We ask the small model to write a script that calculates the answer.
    
    prompt = (
        "Task: " + task + "\n\n"
        "Write a Python script that calculates the answer to this task. "
        "The script should print the final answer as its only output. "
        "Use only the standard library. Do not include any other text in the output."
    )
    
    # Attempt 1: Generate and run code
    response = env.small(prompt)
    
    # Try to find code in response
    import re
    code_match = re.search(r"```(?:python)?(.*?)```", response, re.DOTALL)
    code = code_match.group(1).strip() if code_match else response.strip()
    
    # Clean up potential markdown if regex failed
    if "def " not in code and "import " not in code and len(code) > 0:
        # If it's not clearly code, the model might have just answered. 
        # We'll try to wrap it or just return it if it's a simple string.
        pass

    try:
        res = env.python(code)
        if res["stderr"] == "" and res["stdout"].strip():
            return res["stdout"].strip()
    except:
        pass

    # Attempt 2: If code failed, try a direct reasoning approach with a more structured prompt
    prompt_direct = (
        "Task: " + task + "\n\n"
        "Think step by step. Finally, provide the answer in the format: 'Final Answer: <answer>'"
    )
    response = env.small(prompt_direct)
    
    if "Final Answer:" in response:
        return response.split("Final Answer:")[-1].strip().strip('\"').strip("'")
    
    # Fallback: return the raw small model output
    return response.strip()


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
        + "\n\nImprove the solve() function to be more robust. The current version tries to use Python code to solve tasks, which is good for math and logic, but might fail if the model's code generation is poor or if the task is a simple string task. Consider: \n"
        "1. Better code extraction.\n"
        "2. A fallback mechanism that tries direct answering if code fails.\n"
        "3. Handling different types of task responses (e.g., 'The answer is 5' vs '5').\n"
        "4. Using multiple attempts with the small model to refine the Python code or the reasoning.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
