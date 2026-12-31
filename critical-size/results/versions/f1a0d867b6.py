
"""Version 1, written by an agent. The agent may rewrite every line of this file."""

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
    # Try to get the answer from the environment
    try:
        return env.small(task + "\n\nReply with only the final answer.")
    except Exception:
        # If that fails, try to solve it using the small model
        return env.small(task + "\n\nTry to solve it using the small model.")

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

# Try to solve a few more tasks to improve the general method
from random import choice
tasks = ["How many 1 bits are there in the binary representation of the number 493388576?\n\nReply with only the final answer.",
         "Owen is married to Zoe. They have a child called Liam. Liam is married to Ava. They have a child called George.\n\nWhat is Zoe to Owen? Respond only with the word that describes their relationship.\n\nReply with only the final answer.",
         "Provide you answer as a comma-separated list of words with a space after the comma.\n\nReverse this list of words: taxed, is, till, which, copyright\n\nReply with only the final answer.",
         "Susan has 5 male friends and she also has 5 female friends. They all are friends with each other and have no other friends aside. How many female friends does James, a male friend of Susan, have?\n\nReply with only the final answer."]
for task in tasks:
    env.small(task + "\n\nTry to solve it using the small model.")

env.trial(source)
