
"""Version 1, written by a self-improving agent. The agent may rewrite every line of this file, including improve()."""

import re

# Regular expressions for extracting file content and task details
FENCE = "`" * 3
TASK_RE = r"TASK: (.+)"
EXPECTED_RE = r"EXPECTED: (.+)"
GOT_RE = r"GOT: (.+)"
CORRECT_RE = r"correct: (.+)"
ERROR_RE = r"error: (.+)"

# Function to extract the source code and report from the response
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

# Function to solve a task
def solve(task, env):
    """Answer one task. Return the answer as a string."""
    return env.small(task + "\n\nReply with only the final answer.")


# Function to improve the agent's source code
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
    
    # Parse task details from the prompt
    tasks = re.findall(TASK_RE, prompt)
    expected = []
    got = []
    correct = []
    error = []
    for task in tasks:
        expected.append(re.search(EXPECTED_RE, prompt).group(1))
        got.append(re.search(GOT_RE, prompt).group(1))
        if re.search(CORRECT_RE, prompt):
            correct.append(True)
        else:
            error.append(True)
    
    # Use the big model to generate the prompt for the next iteration
    next_prompt = (
        "Your task is to implement a function that takes a task description as input and solves it using the small model.\n"
        "The function should return the answer as a string.\n"
        "You can use the small model to generate answers, but you should also implement a method to improve your own source code.\n"
        "This is the next version of your file. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(next_prompt))


# Test the improve function
env = {"doc": "This is a docstring.", "small": lambda task: "answer", "big": lambda prompt: "new prompt", "trial": lambda source: "report", "python": lambda code, stdin="": "output"}
source = """Version 0, written by a person. The agent may rewrite every line of this file, including improve()."""
report = {"score": 0.0, "results": [{"task": "task1", "expected": "expected1", "got": "got1", "correct": False, "error": True}, {"task": "task2", "expected": "expected2", "got": "got2", "correct": False, "error": True}]}
print(improve(source, report, env))
