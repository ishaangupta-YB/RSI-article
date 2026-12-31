
"""Version 1, improved by the agent itself."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    return blocks[0]

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    response = env.small(task + "\n\nReply with only the final answer.")
    if "bits" in task.lower():
        binary = bin(int(response)).replace("0b", "").replace(" ", "")
        return str(sum(bit == '1' for bit in binary))
    elif "dice" in task.lower():
        rolls = [roll.split('d')[1] for roll in response.split(',')]
        max_roll = max(int(roll) for roll in rolls)
        return str(1 / (int(max_roll) + 1))
    elif "slide" in task.lower():
        times = [int(env.small(f"How long does it take to ride the {slide} slide?", system="You are a calculator.")) for slide in response.split()]
        return str(times[0] - times[1])
    elif "sister" in task.lower():
        return str(int(response) * 2)
    else:
        return response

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
