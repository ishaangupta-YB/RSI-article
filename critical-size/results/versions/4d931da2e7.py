
"""Version 1, written by a self-improving agent. The agent may rewrite every line of this file, including improve()."""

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
        return str(eval(task))
    except Exception:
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

# Initialize a dictionary to store the results of each task
task_results = defaultdict(dict)

# Initialize a dictionary to store the results of each environment
env_results = defaultdict(dict)

# Initialize a dictionary to store the results of each source
source_results = defaultdict(dict)

# Initialize the score
score = 0

# Initialize the results
results = []

# Initialize the history
history = []

# Define a function to run a trial
def run_trial(env, source):
    global score, results
    results = []
    for _ in range(10):
        task = env.trial(source)
        expected = task["expected"]
        got = solve(task["task"], env)
        results.append({"task": task["task"], "expected": expected, "got": got, "correct": expected == got, "error": expected != got})
    score = sum(r["correct"] for r in results) / len(results)
    return results

# Define a function to update the results of a source
def update_source_results(source, results):
    global source_results, history
    source_results[source] = results
    history.extend(results)

# Define a function to update the results of an environment
def update_env_results(env, results):
    global env_results
    env_results[env] = results

# Define a function to update the results of a task
def update_task_results(task, results):
    global task_results
    task_results[task] = results

# Define a function to load the results of a source
def load_source_results(source):
    global source_results
    return source_results[source]

# Define a function to load the results of an environment
def load_env_results(env):
    global env_results
    return env_results[env]

# Define a function to load the results of a task
def load_task_results(task):
    global task_results
    return task_results[task]

# Define a function to run a trial for each source
def run_trials():
    global score, results
    for source in [extract(env.doc)]:
        results = run_trial(env, source)

# Define a function to update the results of all sources
def update_all_results():
    global score, results
    for source in [extract(env.doc)]:
        results = update_source_results(source, run_trial(env, source))

# Define a function to run the improvements
def run_improvements():
    global source, report, env
    for _ in range(10):
        source = improve(source, report, env)
        env = env
        run_trials()

# Define a function to load the results of all sources
def load_all_results():
    global score, results
    for source in [extract(env.doc)]:
        results = load_source_results(source)

# Define a function to run the improvements
def run_improve():
    global source, report, env
    for _ in range(10):
        source = improve(source, report, env)
        env = env
        run_trials()

def main():
    global env, source, report
    env = env
    source = extract(env.doc)
    report = {"score": 0, "results": []}
    run_improvements()
    print("YOUR SCORE:", report["score"])
    print("SOME TASKS YOU GOT WRONG:\n" + "\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in report["results"] if not r["correct"]))

if __name__ == "__main__":
    main()
