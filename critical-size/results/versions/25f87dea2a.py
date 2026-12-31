"""Version 2, self-improved. Focus: robust code extraction, better prompts, verification."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Try fenced blocks first, then the whole reply."""
    # Try fenced code blocks
    # Look for