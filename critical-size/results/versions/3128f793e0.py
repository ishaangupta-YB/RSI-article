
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
        reply = env.small(task + "\n\nReply with only the final answer.")
    except Exception:
        # If the small model fails, try to solve it using the big model
        reply = env.small(task + "\n\nReply with only the final answer.")
    
    # If the reply is not a number, try to parse it as a mathematical expression
    if not reply.replace('.', '', 1).replace('-', '', 1).isdigit():
        try:
            reply = str(eval(reply))
        except Exception:
            # If the evaluation fails, return the reply as is
            pass
    
    return reply


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    
    # Identify the tasks that were solved incorrectly
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    
    # Create a prompt for the big model based on the incorrect tasks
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
    
    # Use the big model to generate a new version of the agent
    new_source = extract(env.big(prompt))
    
    # If the new version is not a valid Python code, return the original source
    try:
        compile(new_source, "agent.py", "exec")
    except (SyntaxError, ValueError):
        return source
    
    # Run the new version on the incorrect tasks to get a new report
    new_report = env.trial(new_source)
    
    # If the new version performs better, return it; otherwise, return the original source
    if new_report["score"] > report["score"]:
        return new_source
    else:
        return source
