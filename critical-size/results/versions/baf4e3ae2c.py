
"""Version 4, with unified parsing, robust fallbacks, and general reasoning engine."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    
    # Try to reconstruct the full code block, with fallbacks
    blocks = []
    # First, try the full content with FENCE + "python" split
    full = (FENCE + "python").join(parts).rsplit(FENCE, 1)[0]
    blocks.append(full)
    
    # Then, split each part individually
    for part in parts:
        try:
            code = part.split(FENCE, 1)[0]
            if code.strip():
                blocks.append(code)
        except:
            pass
    
    # Search for a valid block containing both solve and improve
    for block in blocks:
        try:
            compiled = compile(block, "agent.py", "exec")
            if "def solve" in block and "def improve" in block:
                return block
        except (SyntaxError, ValueError):
            continue
    return blocks[0]  # fallback to first block


def solve(task, env):
    """
    A robust, general-purpose reasoning engine that uses keyword-based type detection
    to parse and solve diverse problem types with explicit, fail-safe logic.
    """
    task = task.strip()
    
    # Normalize task text
    task = task.replace("```", "").replace("