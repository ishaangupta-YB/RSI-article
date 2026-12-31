
"""Version 1, written by a self-improving agent. The agent may rewrite every line of this file, including improve()."""

import os
import re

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
        return env.small(task + "\n\nReply with only the final answer.")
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
    new_source = extract(env.big(prompt))
    if new_source == source:
        # If the new source is the same as the old source, try to improve it
        new_source = source
        for i in range(4):
            new_source = env.small(new_source + "\n\nReply with a new version of the file.")
            if new_source != source:
                break
        if new_source == source:
            raise Exception("Failed to improve the source code")
    return new_source

env = # Initialize env object

if __name__ == "__main__":
    report = {}
    for _ in range(10):
        task = # Generate a task
        report["results"].append({
            "task": task,
            "expected": # Get the expected answer,
            "got": solve(task, env),
            "correct": # Check if the answer is correct,
            "error": ""
        })
    improve(source="Version 0", report=report, env=env)
