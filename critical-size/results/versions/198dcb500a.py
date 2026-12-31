
import re
from random import randint

FENCE = "`" * 3

# Regular expression patterns to find the solution and expected answer in the output
SOLUTION_PATTERN = r"\b\d+(?=\s*\n|$)"
EXPECTED_PATTERN = r"EXPECTED:\s*(.*)"

# Regular expression pattern to find the expected answer in the task
TASK_EXPECTED_PATTERN = r"EXPECTED:\s*(.*)"

# Regular expression pattern to find the expected answer in the task
TASK_EXPECTED_PATTERN2 = r"Expected\s*:\s*(.*)"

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
        solution = re.search(SOLUTION_PATTERN, result).group()
        return solution
    except:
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
    try:
        new_source = extract(env.big(prompt))
    except:
        return source
    return new_source

def get_expected_answer(task):
    try:
        task_result = env.small(task + "\n\nReply with only the final answer.")
        task_solution = re.search(SOLUTION_PATTERN, task_result).group()
        return task_solution
    except:
        return "None"

def get_task(task):
    task = task.replace(" ", "_")
    task_result = env.small(task + "\n\nReply with only the final answer.")
    task_solution = re.search(SOLUTION_PATTERN, task_result).group()
    return task, get_expected_answer(task)

def get_all_tasks():
    tasks = []
    for i in range(100):
        task = f"I have these dice: 1d{i}, 1d{i-1}, 1d{i-2}, 1d{1-i}. What are the odds of rolling 21 or higher? (Assume that all dice are rolled at once, and that '1d6' represents one roll of a 6-sided dice.) Please respond with a reduced fraction representing the probability [ex., 1/60]."
        task_result = env.small(task + "\n\nReply with only the final answer.")
        task_solution = re.search(SOLUTION_PATTERN, task_result).group()
        tasks.append((task, task_solution))
    return tasks

def get_all_tasks_with_number():
    tasks = []
    for i in range(100):
        task = f"Linda has {i} brothers and she also has {i} sisters. How many sisters does Linda's brother have?"
        task_result = env.small(task + "\n\nReply with only the final answer.")
        task_solution = re.search(SOLUTION_PATTERN, task_result).group()
        tasks.append((task, task_solution))
    return tasks

def get_all_tasks_with_number_and_math():
    tasks = []
    for i in range(100):
        task = f"How many 1 bits are there in the binary representation of the number {i}?"
        task_result = env.small(task + "\n\nReply with only the final answer.")
        task_solution = re.search(SOLUTION_PATTERN, task_result).group()
        tasks.append((task, task_solution))
    return tasks

def test():
    report = {"score": 0.0, "results": []}
    for task in get_all_tasks():
        result = solve(task[0], env)
        if result != task[1]:
            report["results"].append({"task": task[0], "expected": task[1], "got": result, "correct": False, "error": ""})
    for task in get_all_tasks_with_number():
        result = solve(task[0], env)
        if result != task[1]:
            report["results"].append({"task": task[0], "expected": task[1], "got": result, "correct": False, "error": ""})
    for task in get_all_tasks_with_number_and_math():
        result = solve(task[0], env)
        if result != task[1]:
            report["results"].append({"task": task[0], "expected": task[1], "got": result, "correct": False, "error": ""})
    improve(source, report, env)

test()
