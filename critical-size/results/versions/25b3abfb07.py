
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
    return env.small(task + "\n\nReply with only the final answer.")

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
        + "\n\nTo improve, consider the following strategies:\n"
        + "1. Use more advanced language models for tasks that require complex reasoning.\n"
        + "2. Implement a more sophisticated scoring system to evaluate the agent's performance.\n"
        + "3. Consider using reinforcement learning to improve the agent's performance.\n"
        + "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))

# Initialize the environment
env = {
    "small": lambda prompt, temperature=0.0, max_tokens=350, system=None: "Your solution here",
    "python": lambda code, stdin="": {"stdout": "Your solution here", "stderr": "Your solution here"},
    "big": lambda prompt, temperature=0.7: "Your solution here"
}

# Define some test cases
test_cases = [
    {
        "task": "On Thursday, John wants to exercise for 3 the amount of time he did on Sunday and Friday combined. On Friday he exercised for 46 minutes. On Sunday he exercised for 21 minutes. How many minutes does he have to exercise on Thursday to reach his goal? Give the result as your final answer. Do not include units.",
        "expected": "201",
        "got": "10"
    },
    {
        "task": "How many 1 bits are there in the binary representation of the number 246276659?",
        "expected": "16",
        "got": "1"
    },
    {
        "task": "I have these dice: 1d20, 1d17, 1d13, 1d2. What are the odds of rolling 30 or higher? (Assume that all dice are rolled at once, and that '1d6' represents one roll of a 6-sided dice.) Please respond with a reduced fraction representing the probability [ex., 1/60].",
        "expected": "1917/4420",
        "got": "1/60"
    },
    {
        "task": "Your task is to convert a number between two different bases. If the target base is > 10, use lowercase letters a-z for digits above 9.",
        "expected": "1a8",
        "got": "1d4"
    }
]

# Initialize the report
report = {
    "score": 0,
    "results": []
}

# Define a function to generate a random task
def generate_task():
    task = {
        "task": "Your task is to " + random.choice(["convert a number to binary", "calculate the sum of two numbers", "determine the day of the week"]) + ".",
        "expected": str(random.randint(1, 100)),
        "got": str(random.randint(1, 100))
    }
    report["results"].append(task)
    return task

# Main loop
while True:
    task = generate_task()
    env_small = env["small"]
    env_big = env["big"]
    answer = env_small(task + "\n\nReply with only the final answer.")
    if answer != task["expected"]:
        report["score"] -= 1
    report["results"].append({"task": task["task"], "expected": task["expected"], "got": answer, "correct": answer == task["expected"], "error": "small model error"})
    if report["score"] <= 0:
        break
    answer = env_big("Your small answer was incorrect. Try again.\n" + task["task"] + "\n\nReply with only the final answer.")
    if answer != task["expected"]:
        report["score"] -= 0.5
    report["results"].append({"task": task["task"], "expected": task["expected"], "got": answer, "correct": answer == task["expected"], "error": "big model error"})

# Improve the agent
improved_source = improve("YOUR CURRENT FILE:\n" + source, report, env)
print(improved_source)
