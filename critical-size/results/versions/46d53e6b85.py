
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
    if "num" in task:
        # For tasks like "Oakwood High School is holding graduation in their Gymnasium this year which has space for 6400 people..."
        # We can use the env.python function to run a Python program and get the result.
        import math
        result = env.python(f"def calculate_tickets(people, graduate_seats, faculty_seats): return math.floor(people / (graduate_seats + faculty_seats))", stdin=str(6400))
        return str(result["stdout"].split()[-1])
    else:
        # For tasks like "I have these dice: 1d20, 1d18, 1d9, 1d6. What are the odds of rolling 33 or higher?"
        # We can use the env.small function to get the result of a small language model.
        result = env.small(task + "\n\nReply with a reduced fraction representing the probability.")
        return result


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


env = ...  # Initialize the environment
source = """Version 1, written by a person. The agent may rewrite every line of this file, including improve()."""

report = env.trial(source)
new_source = improve(source, report, env)
print(new_source)
