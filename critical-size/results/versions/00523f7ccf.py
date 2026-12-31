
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
    The small model is unreliable at arithmetic and logic but decent at Python.
    To improve accuracy, we use a 'Plan-then-Code' approach.
    1. Ask the small model to reason about the task and write a Python script.
    2. Execute the script.
    3. If it fails or produces no output, try a second attempt with a refined prompt.
    """
    
    # Strategy: Force the model to think step-by-step inside a Python script.
    # This helps with Caesar ciphers, base conversion, and logic puzzles.
    system_prompt = (
        "You are a precise Python programmer. Solve the task by writing a script. "
        "Use Python's capabilities for math, string manipulation, and logic. "
        "The script must print ONLY the final answer to stdout."
    )
    
    user_prompt = (
        f"TASK: {task}\n\n"
        "Write a Python program to solve this. "
        "1. Analyze the requirements carefully.\n"
        "2. Implement a robust solution.\n"
        "3. Print only the final result.\n"
        "Python code:"
    )
    
    # First attempt
    response = env.small(user_prompt, temperature=0.0, system=system_prompt)
    
    code = ""
    if "```python" in response:
        code = response.split("```python")[1].split("```")[0]
    elif "```" in response:
        code = response.split("```")[1].split("```")[0]
    else:
        code = response

    result = env.python(code)
    stdout = result.get("stdout", "").strip()
    
    # If the code worked and produced output, return it.
    if stdout and not result.get("stderr"):
        return stdout

    # Second attempt: If it failed, try asking the model to provide the answer directly
    # but guided by its own reasoning (Chain of Thought).
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Step-by-step reasoning:\n"
    )
    reasoning = env.small(fallback_prompt, temperature=0.0)
    
    final_prompt = (
        f"Task: {task}\n"
        f"Reasoning: {reasoning}\n\n"
        "Based on the reasoning above, provide the final answer as a short string. "
        "Do not explain, just provide the answer."
    )
    
    return env.small(final_prompt, temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The current strategy uses a small model to generate Python code. "
        "Refine the prompting to ensure the small model handles edge cases (like hex prefixes, case sensitivity, and exact wording) and uses Python for everything it's bad at (math, ciphers).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
