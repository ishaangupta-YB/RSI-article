"""Version 2. Advanced reasoning loop with error-correcting Python execution and aggressive code extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    # Try to find the most complete block containing both required functions
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]


def solve(task, env):
    """
    Answer one task using a robust Python-centric reasoning loop.
    The agent forces the small model to use Python for math, logic, and string manipulation.
    Includes an error-correction loop where stderr is fed back to the model.
    """

    def attempt_python_solution(prompt_text, max_retries=2):
        current_prompt = prompt_text
        for attempt in range(max_retries + 1):
            script_reply = env.small(current_prompt, temperature=0.0)
            
            # Aggressive code extraction
            code = ""
            if "