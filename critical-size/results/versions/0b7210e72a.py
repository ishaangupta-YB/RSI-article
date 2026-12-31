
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
    try:
        # Try to solve the task using the small language model
        return env.small(task + "\n\nReply with only the final answer.")
    except Exception:
        # If the small model fails, try to solve the task using the big model
        try:
            return env.big(task + "\n\nReply with only the final answer.")
        except Exception:
            # If both models fail, raise an exception
            raise Exception("Failed to solve task")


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


def solve_task(env, task, expected_answer):
    """Solve a task and get the answer."""
    try:
        # Try to solve the task using the small language model
        return env.small(task + "\n\nReply with only the final answer.")
    except Exception:
        # If the small model fails, try to solve the task using the big model
        try:
            return env.big(task + "\n\nReply with only the final answer.")
        except Exception:
            # If both models fail, raise an exception
            raise Exception("Failed to solve task")


def improve_from_report(report, env):
    """Improve the code based on a report."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + env.doc
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    try:
        # Use the report to improve the code
        return improve_from_report(report, env)
    except Exception:
        # If the report is empty, try to improve the code based on the source
        try:
            return source
        except Exception:
            # If all else fails, return the original source
            return source


# Test the improved functions
env = ...  # Initialize the environment
report = ...  # Get the report
source = ...  # Get the source code
new_source = improve(source, report, env)
print(new_source)
