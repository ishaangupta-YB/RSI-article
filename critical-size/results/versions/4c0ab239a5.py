"""Version 3: Better prompts, more robust extraction, and validation."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract the first valid Python code block from a reply."""
    if not reply:
        return None
    
    # Try