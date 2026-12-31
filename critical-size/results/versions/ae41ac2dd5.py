
"""Version 1, improved."""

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
    # First try with small model
    try:
        answer = env.small(task + "\n\nReply with only the final answer.")
    except:
        answer = ""
    
    # If answer is empty, try python solver
    if not answer.strip():
        try:
            solver = r"""
import re
task = """ + task + r"""

# Try to solve the task
# ...
"""
            result = env.python(solver)
            answer = result["stdout"].strip()
        except:
            answer = ""
    
    return answer
