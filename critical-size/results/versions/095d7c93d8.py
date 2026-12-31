
def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split("```python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = ["```python".join(parts).rsplit("```", 1)[0]] + [p.split("```", 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = f"Please answer this task: {task}\n\nReply with only the final answer."
    return env.small(prompt, temperature=0.2, max_tokens=400)

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    prompt = (
        "Reflect on your performance. You're an agent that improves itself. Your whole program is one Python file.\n"
        "Rewrite it so solve() gets more tasks right. Improve the general method for unseen tasks.\n"
        "You may change improve() too. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze your mistakes, and improve your code. Reply with the complete new file in one ```python code block."
    )
    return extract(env.big(prompt, temperature=0.7))

def better_solve(task, env):
    """A better approach to solve tasks."""
    # Use big model to generate a Python function for the task
    prompt = f"Write a Python function to solve this task: {task}\n\nReply with only the function definition."
    function = env.big(prompt, temperature=0.7)

    # Run the function with the task as input
    result = env.python(f"def f(task):\n{function}\nprint(f(task).strip())", stdin=task)

    return result["stdout"].strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    # Check if solve() is using the new method
    if "def better_solve" not in source:
        source = source.replace("def solve(task, env):", "def solve(task, env):\n    return better_solve(task, env)")
    else:
        # If it is, try to improve the method itself
        prompt = (
            "Reflect on your performance. You're an agent that improves itself. Your whole program is one Python file.\n"
            "Rewrite the better_solve() function so it gets more tasks right. Improve the general method for unseen tasks.\n"
            "You may change other parts of the file too. Keep both functions and their arguments.\n\n"
            + env.doc
            + "\n\nYOUR CURRENT FILE:\n" + source
            + "\n\nYOUR SCORE: " + str(report["score"])
            + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
            + "\n\nAnalyze your mistakes, and improve your code. Reply with the complete new file in one ```python code block."
        )
        return extract(env.big(prompt, temperature=0.7))
