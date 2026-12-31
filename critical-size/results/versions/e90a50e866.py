
"""Version 1, improved version of the agent file."""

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
    # Use env.python to execute a small script that can handle arithmetic and base conversion reliably.
    if "hex" in task.lower() or "base" in task.lower():
        # For tasks involving hex or base conversion, use env.python to execute a more reliable script.
        code = """
import sys
import re

def solve_task():
    # Extract the numbers and operation from the task string
    match = re.search(r'0x([0-9A-Fa-f]+)', task)
    if not match:
        return "Invalid task format"
    num1 = int(match.group(1), 16)
    match = re.search(r'0x([0-9A-Fa-f]+)', task)
    if not match:
        return "Invalid task format"
    num2 = int(match.group(1), 16)
    result = (num1 * num2)
    # Ensure the result is formatted as a hexadecimal value without any prefix
    return hex(result)[2:].upper()

if __name__ == "__main__":
    print(solve_task())
"""
        result = env.python(code)
        return result["stdout"].strip()
    else:
        # For other tasks, use the small model as before.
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
