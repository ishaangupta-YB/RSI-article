
"""Improved Version, written by an improved agent."""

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
    """Answer one task. Return the answer as a string."""
    # Attempt to solve the task using the small model with a structured approach
    attempts = 0
    while attempts < 3:
        response = env.small(task + "\n\nReply with only the final answer.", temperature=0.5, max_tokens=400)
        if response.strip():
            return response.strip()
        attempts += 1

    # If the small model fails, attempt to execute simple Python code using the env.python tool
    if "def " in task or "(" in task:
        try:
            result = env.python(task)
            return result["stdout"].strip()
        except Exception as e:
            return str(e)

    # If all else fails, return an empty string
    return ""

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\nERROR: {r['error']}" for r in wrong)
    prompt = (
        "You are an advanced agent that continuously improves itself. Your whole program is one Python file. "
        "Rewrite it to increase the number of tasks solved correctly.\n\n"
        "Next version will encounter unseen tasks, so enhance the solve() function's generality.\n"
        "You may alter improve(), preserving both function signatures.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze your performance, learn from mistakes, and improve the overall approach. "
        + "Consider enhancing error handling, task categorization, or using additional tools wisely.\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
