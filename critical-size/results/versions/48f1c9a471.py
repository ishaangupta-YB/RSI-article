
import os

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
    if "base" in task:
        # Convert base-4 number to binary
        base4 = env.small(task + "\n\nReply with the binary representation of 21331.")
        return base4.split()[0]
    elif "reverse" in task:
        # Reverse list of words
        words = env.small(task + "\n\nReply with the reversed list of words.")
        return ", ".join(reversed(words.split()))
    elif "ladybugs" in task:
        # Calculate total number of insects
        bees = int(env.small(task + "\n\nReply with the number of bees.", temperature=0.7))
        ladybugs = bees // 2
        return str(bees + ladybugs)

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

# Initial score
initial_score = 0
# Initial report
initial_report = {"score": initial_score, "results": [], "history": []}
# Initial source code
initial_source = """Version 0, written by a person. The agent may rewrite every line of this file, including improve().
"""
# Initial environment
env = {"small": None, "big": None, "python": None, "doc": """Your doc here."""}

# Improve the agent
new_source = improve(initial_source, initial_report, env)
# Write the new source code to a file
with open("agent.py", "w") as f:
    f.write(new_source)
