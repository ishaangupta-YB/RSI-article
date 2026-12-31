
"""Version 1, written by an agent. The agent may rewrite every line of this file, including improve()."""

FENCE = "`" * 3

import random
import string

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
    if "reverse" in task:
        return ", ".join(task.split()[::-1])
    elif "count" in task:
        count = 0
        for char in env.small(task):
            if char == '8': count += 1
        return str(count)
    elif "convert" in task:
        from_ = int(task.split()[0], 15)
        to = int(task.split()[2])
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        result = ""
        while from_ > 0:
            result = digits[from_ % to] + result
            from_ //= to
        return result
    elif "alternating" in task:
        swaps = 0
        for i in range(len(task) - 1):
            if task[i] != task[i+1]:
                continue
            for j in range(i+1, len(task)):
                if task[j] != task[i]:
                    task = task[:i] + task[j] + task[i+1:j] + task[i] + task[j+1:]
                    swaps += 1
                    break
        return str(swaps) if swaps != -1 else "-1"
    else:
        raise ValueError("Unknown task")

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
        + "\n\nReply with the complete new file in one ```python code block."
    )
    return extract(env.big(prompt))

# Initialize the environment
env = {"small": lambda prompt, temperature=0.0, max_tokens=350, system=None: "small model output", 
       "python": lambda code, stdin="": "python execution result", 
       "big": lambda prompt, temperature=0.7: "big model output", 
       "trial": lambda source: "trial report", 
       "doc": "this is the doc"}
