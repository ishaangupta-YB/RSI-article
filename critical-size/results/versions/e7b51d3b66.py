
import re
import random

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "<string>", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]

def run_code(code, stdin=""):
    """Run a Python snippet and return its output."""
    return env.python(code, stdin)["stdout"].strip()

def small_prompt(task):
    """Generate a prompt for the small model to solve a task."""
    return env.small(task + "\n\nReply with only the final answer.")

def big_prompt(source, report):
    """Generate a prompt for the large model to improve the agent."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        f"You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        f"The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        f"You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        f"{env.doc}\n\nYOUR CURRENT FILE:\n{source}\n\nYOUR SCORE: {report['score']}\n\n"
        f"SOME TASKS YOU GOT WRONG:\n{cases}\n\nReply with the complete new file in one {FENCE}python code block."
    )
    return env.big(prompt)

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    attempts = 3
    while attempts > 0:
        attempts -= 1
        reply = small_prompt(task)
        match = re.search(r"\b\d+(\.\d+)?\b|\b[01]+\b", reply)
        if match:
            return match.group()

        # If the small model doesn't provide a numeric answer, try again with a different approach
        if attempts == 0:
            # Add more specific prompts or use a different strategy based on the task description
            # For example, if the task involves converting between bases, use a different approach
            if "convert" in task.lower() and "base" in task.lower():
                # Implement a custom function to convert between bases
                pass
            else:
                # Fall back to the small model's initial response
                return reply

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    if report["score"] == 1.0:
        return source  # No improvement needed

    prompt = big_prompt(source, report)
    return extract(prompt)
