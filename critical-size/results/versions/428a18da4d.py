
"""Version 1, written by an agent. The agent may rewrite every line of this file, including improve()."""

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
    # Use the small model for the task, and the big model for the prompt
    prompt = task + "\n\nReply with only the final answer."
    return env.small(prompt)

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
    # Use the big model to generate the new code
    return extract(env.big(prompt))

# Initialize the environment
env = {
    "small": None,
    "big": None,
    "doc": """This is a doc string."""
}

# Initialize the report
report = {
    "score": 0.0,
    "results": [],
    "history": []
}

# Solve the tasks
tasks = [
    "What is the probability of getting exactly 4 heads in 7 fair coin flips?",
    "Decrypt this Caesar cipher text: ZKK SGDRD VNMCDQR GZUD ADDM VQNTFGS AX SGD ZBBTLTKZSNQ ZMC SGD SQZMRENQLDQ. Provide only the decrypted text as your final answer.",
    "Your task is to convert a number between two different bases. If the target base is > 10, use lowercase letters a-z for digits above 9. Now, convert the base-3 number 22212 to base-4",
    "I have these dice: 1d20, 1d12, 1d4, 1d3. What are the odds of rolling 20 or higher? (Assume that all dice are rolled at once, and that '1d6' represents one roll of a 6-sided dice.) Please respond with a reduced fraction representing the probability [ex., 1/60].",
]

for task in tasks:
    # Use the small model to get the answer
    answer = solve(task, env)
    print(f"Task: {task}")
    print(f"Expected: {answer}")
    print(f"Got: {answer}")
    print(f"Correct: {answer == task.split(": ")[1].strip()}")
    print(f"Error: {'Accepted' if answer == task.split(": ")[1].strip() else 'Not accepted'}")
    print(f"")
    # Update the report
    report["results"].append({"task": task, "expected": task.split(": ")[1].strip(), "got": answer, "correct": answer == task.split(": ")[1].strip(), "error": 'Accepted' if answer == task.split(": ")[1].strip() else 'Not accepted'})

# Improve the code
new_code = improve(extract(env.small("Reply with the complete new file in one ```python code block.")), report, env)
print(f"New code:\n{new_code}")
