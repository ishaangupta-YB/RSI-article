"""Version 2. Improved solve() with an iterative REPL loop, error feedback, and robust extraction."""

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
    Answer one task using an iterative Python-based reasoning loop.
    The agent attempts to write a script, executes it, and if it fails,
    feeds the error back to the model to fix the code.
    """

    def get_code(prompt):
        res = env.small(prompt, temperature=0.0)
        if "