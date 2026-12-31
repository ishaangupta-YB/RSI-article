
def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    blocks = reply.split("```python")[1:][::2]
    for block in blocks:
        try:
            code = "```python" + block + "```"
            compile(code, "<string>", "exec")
            return code
        except (SyntaxError, ValueError):
            continue
    raise ValueError("no valid Python code block found in the reply")

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    solution = env.small(task + "\n\nReply with only the final answer.")
    return solution.strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong_tasks = [r for r in report["results"] if not r["correct"]][:4]
    task_strings = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong_tasks
    )
    prompt = (
        f"You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        f"The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        f"You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        f"{env.doc}\n\nYOUR CURRENT FILE:\n{source}\n\nYOUR SCORE: {report['score']}\n\nSOME TASKS YOU GOT WRONG:\n{task_strings}\n\n"
        f"Reply with the complete new file in one ```python code block."
    )
    return extract(env.big(prompt))

