
"""Version 1, written by an agent that improves itself. The agent may rewrite every line of this file, including improve()."""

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
    
    # Try to solve the task using the small model
    try:
        return env.small(task + "\n\nReply with only the final answer.")
    except Exception:
        pass
    
    # If the small model fails, try to use the big model to generate a solution
    try:
        prompt = "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        prompt += "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        prompt += "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        prompt += env.doc + "\n\n"
        prompt += "TASK: " + task + "\n\n"
        prompt += "Reply with the final answer as a string."
        return env.big(prompt)
    except Exception:
        pass
    
    # If both models fail, return an error message
    return "Error: unable to solve task"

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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
