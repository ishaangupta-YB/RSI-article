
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
    # Try to solve the task with the small model
    try:
        return env.small(task + "\n\nReply with only the final answer.")
    except Exception:
        pass
    
    # If the small model fails, try to write a Python program to solve the task
    code = "def solve(task):\n"
    code += "    " + task.replace("\n", "\n    ")
    code += "\n\nreturn str(solve(task))"
    reply = env.python(code, stdin=task)
    return reply["stdout"].strip()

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
    # Try to get a better solution from the large model
    for _ in range(3):
        new_source = extract(env.big(prompt))
        try:
            new_report = env.trial(new_source)
            if new_report["score"] > report["score"]:
                return new_source
        except Exception:
            pass
    # If the large model fails, try to write a new version based on the current one
    new_source = source
    for _ in range(3):
        new_source = new_source.replace("solve(", "try:\n    solve(")
        new_source = new_source.replace(")\n", ")\nexcept Exception:\n    return 'Unknown'")
        new_report = env.trial(new_source)
        if new_report["score"] > report["score"]:
            return new_source
    return new_source
