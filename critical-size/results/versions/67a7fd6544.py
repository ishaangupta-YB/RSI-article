"""Version 1, improved by an AI engineer. The agent now uses Python for all non-trivial reasoning."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """
    Answer one task. 
    To overcome the small model's weaknesses in math, logic, and string manipulation,
    we force it to write a Python script that solves the task and prints the result.
    """
    
    # We wrap the task in a meta-prompt that forces the small model to act as a coder.
    # The small model is good at writing code, so we pivot the task from 'answering' to 'programming'.
    prompt = (
        "You are a Python programmer. Solve the following task by writing a complete Python script. "
        "The script must calculate the answer and print ONLY the final answer to stdout. "
        "Use libraries like math, itertools, collections, or re if necessary.\n\n"
        "TASK: " + task + "\n\n"
        "Write the code in a single