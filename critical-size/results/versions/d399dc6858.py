
"""Version 1, written by an agent that improves itself."""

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
    # Try to parse the task
    try:
        task = eval(task)
    except Exception:
        pass

    # Use the small model to get an initial answer
    reply = env.small(task + "\n\nReply with only the final answer.")
    initial_answer = reply.splitlines()[-1]

    # If the small model didn't answer, try to use the big model
    if not initial_answer:
        reply = env.small(task + "\n\nReply with only the final answer. If you can't answer, try to give a Python expression that would give the answer.")
        initial_answer = reply.splitlines()[-1]

    # If the big model still didn't answer, try to write a Python program
    if not initial_answer:
        return "Write a Python program to answer the task."

    # If the small model gave a correct answer, return it
    if env.small(initial_answer + "\n\nIs this answer correct?") == "yes":
        return initial_answer

    # Otherwise, try to write a Python program
    try:
        code = env.python(initial_answer + "\n\nIs this answer correct?", stdin=initial_answer)
        if code["stdout"] == "yes":
            return initial_answer
    except Exception:
        pass

    # If all else fails, return a default answer
    return "Unknown"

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
