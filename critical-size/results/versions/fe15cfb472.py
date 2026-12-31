"""Version 2. Improved solve() with a robust REPL-style loop, error feedback, and strict instruction enforcement."""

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
    """
    Answer one task using a Python-based reasoning loop.
    The agent forces the small model to write code for any logic/math/string task.
    It implements a feedback loop: if code fails, the error is sent back to the model.
    """
    
    # Step 1: The "Code-First" Prompt
    # We explicitly tell the model that it is a coding assistant.
    prompt = (
        f"Task: {task}\n\n"
        "You are a Python expert. To solve this task, write a complete Python script. "
        "The script must:\n"
        "1. Handle all math, logic, string manipulation, or probability calculations.\n"
        "2. Use the standard library (math, itertools, collections, etc.).\n"
        "3. Print ONLY the final answer as the very last line of output.\n"
        "4. Do not include any conversational text or explanations in the output.\n"
        "5. Ensure the output format matches the task's requirement (e.g., a fraction, a hex value, or a single word)."
    )

    def get_code(p):
        reply = env.small(p, temperature=0.0)
        if "