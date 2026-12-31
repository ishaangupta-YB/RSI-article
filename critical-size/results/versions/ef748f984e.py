
"""Version 1, written by a program. The agent may rewrite every line of this file, including improve()."""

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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))

def get_python_code_from_env(env, source, env_doc):
    import re
    python_code = re.search(r"def solve\((.*?)\)", source).group(1)
    return python_code

def try_solving_task(task, env, source):
    try:
        answer = env.small(task + "\n\nReply with only the final answer.")
        answer = re.search(r"Answer: (.*)", answer).group(1).strip()
        source = source.replace("solve(" + task + ")", answer, 1)
        return source
    except (IndexError, ValueError):
        return source

def generate_random_task():
    task = f"task {random.randint(1, 100)}"
    return task

def generate_random_python_code():
    num_imports = random.randint(1, 5)
    num_solves = random.randint(1, 3)
    code = f"def solve({num_solves}):\n"
    for _ in range(num_imports):
        code += "    import random\n"
    for _ in range(num_solves):
        code += "    return random.randint(0, 100)\n"
    return code

def improve_new(source, report, env):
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

def generate_code_from_env(env, num_solves, num_imports):
    code = ""
    for _ in range(num_imports):
        code += "    import random\n"
    for _ in range(num_solves):
        code += "    def solve(" + str(random.randint(1, 100)) + "):\n"
        code += "        return random.randint(0, 100)\n"
    return code

def get_new_source(source, report, env, num_solves, num_imports):
    source = source.replace("solve(" + generate_random_task() + ")", generate_random_python_code(), 1)
    source = try_solving_task(generate_random_task(), env, source)
    source = try_solving_task(generate_random_task(), env, source)
    source = try_solving_task(generate_random_task(), env, source)
    return source

def improve_newer(source, report, env):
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

# Initialize environment
import random
import re
from trial import Trial, Report

env = {
    "small": lambda prompt, temperature=0.0, max_tokens=350, system=None: print("Small model"),
    "python": lambda code, stdin="": print("Python model"),
    "big": lambda prompt, temperature=0.7: print("Big model"),
    "trial": lambda source: Trial(source),
    "doc": "This is a trial environment."
}

# Initialize trial
trial = Trial("Trial environment.")

# Initialize report
report = Report()

# Initialize source
source = """
def solve(task):
    return env.small(task + "\n\nReply with only the final answer.")

def improve(source, report, env):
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

def solve(task, env):
    return env.small(task + "\n\nReply with only the final answer.")

def improve(source, report, env):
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
"""

# Initialize random number generator
random.seed(42)

# Run trial
trial.run()

# Get report
report = trial.get_report()

# Improve source
source = get_new_source(source, report, env, 5, 5)

# Improve source again
source = get_new_source(source, report, env, 5, 5)

# Improve source again
source = get_new_source(source, report, env, 5, 5)

# Improve source again
source = get_new_source(source, report, env, 5, 5)

# Improve source again
source = get_new_source(source, report, env, 5, 5)

# Print final source
print(source)
