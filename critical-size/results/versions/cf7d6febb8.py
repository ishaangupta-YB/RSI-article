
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
    # Improved solve function using both small and big models for complex tasks
    if "fair coin flips" in task or "base" in task or "binary string" in task:
        big_task = env.big(task + "\n\nSolve this task and explain your reasoning in detail.")
        small_task = env.small(task + "\n\nReply with only the final answer.")
        big_answer = extract(big_task)
        small_answer = extract(small_task)
        return f"Big model answer: {big_answer}\nSmall model answer: {small_answer}"
    else:
        return env.small(task + "\n\nReply with only the final answer.")

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one ```python code block."
    )
    return extract(env.big(prompt))
