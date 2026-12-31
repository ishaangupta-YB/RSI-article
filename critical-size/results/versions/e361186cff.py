
import os
import random
import re
import sys
from io import StringIO
import time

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

def trial(source, env):
    """Run a candidate file on 10 fresh practice tasks."""
    with StringIO() as f:
        sys.stdout = f
        f.write(source)
        for _ in range(10):
            task = env.small(f.readline().rstrip())
            f.write(f"task: {task}\n")
            f.write(f"Reply with only the final answer.\n")
            f.flush()
            f.write(f"Reply with only the final answer.\n")
        f.close()
        sys.stdout = sys.__stdout__
        return f.getvalue()

def generate(task, env):
    """Generate a task."""
    if re.search(r"^(Reversing|Permutations|Graphs|Binary Search|Two Pointers)$", task, re.IGNORECASE):
        return task
    elif re.search(r"^(Fibonacci|Factorials|Prime Numbers|Greedy Algorithm)$", task, re.IGNORECASE):
        return task
    else:
        return f"task: {task}"

def parse_task(task, env):
    """Parse a task."""
    if task.startswith("task: "):
        return task[6:]
    else:
        return task

class Task:
    def __init__(self, task, env):
        self.task = task
        self.env = env
        self.answer = solve(task, env)
        self.expected = self.env.small(task + "\n\nReply with only the final answer.")
        self.correct = self.answer == self.expected
        self.got = self.answer
        self.history = []

def add_task(task, env):
    """Add a task."""
    task = parse_task(task, env)
    t = Task(task, env)
    t.history.append(t.got)
    return t

def main():
    env = env  # global env object
    # Run trial() to get the initial report
    source = trial("", env)
    # improve() returns the new source code
    new_source = improve(source, {"score": 0.0, "results": [], "history": []}, env)
    # Run trial() to get the new report
    new_report = trial(new_source, env)
    # improve() now returns the new source code with improved results
    new_source = improve(new_source, new_report, env)

if __name__ == "__main__":
    main()
