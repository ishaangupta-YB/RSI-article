"""Version 2. Implemented a robust Python-based reasoning loop with error feedback, 
aggressive code extraction, and multi-stage correction to handle math, logic, and string tasks."""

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
    Solve tasks by forcing the small model to use Python for any non-trivial logic.
    Includes a self-correction loop where stderr is fed back to the model.
    """

    def attempt_python_solve(prompt_text, max_retries=2):
        for attempt in range(max_retries + 1):
            script_reply = env.small(prompt_text, temperature=0.0)
            
            # Aggressive extraction
            code = ""
            if "