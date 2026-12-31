
import re
from collections import defaultdict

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
    try:
        result = env.small(task + "\n\nReply with only the final answer.")
        match = re.search(r"^(.+)$", result)
        if match:
            return match.group(1)
    except Exception as e:
        print(f"Error: {e}")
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))

# Define a dictionary to store the results of each task
task_results = defaultdict(list)

# Use the environment to solve each task and store the results
for task in [
    "Logan is married to Karen. They have a child called Ryder. Ryder is married to Lucy.",
    "Your task is to convert a number between two different bases.",
    "Solve the following problem: Reverse this list of words: perform, than, day",
    "Taylor went to their greenhouse to pick some cherries and found half as many ladybugs as bees in the plot. If there were 174 bees, calculate the total number of insects in the plot."
]:
    answer = solve(task, env)
    task_results[task].append((answer, task))

# Use the environment to generate a report for the next version
report = env.trial(source)
