
"""Version 1, improved by the agent."""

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
    # Attempt to solve the task using the small model
    small_answer = env.small(task + "\n\nReply with only the final answer.")
    try:
        # Compile the small model's response to check if it's a valid Python program
        compile(small_answer, "<string>", "exec")
        # If it's a valid program, run it and return the output
        return env.python(small_answer)["stdout"].strip()
    except (SyntaxError, ValueError):
        pass

    # If the small model's response is not a valid Python program, try to extract the answer
    if small_answer.strip():
        return small_answer.strip()

    # If all else fails, return an empty string
    return ""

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
        + "\n\nGiven a task, first try to solve it by writing a short Python program using the small model. If the model's response is not a valid program, try to extract the answer directly from the response. If all else fails, return an empty string.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
