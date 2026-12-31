"""Version 4: Robust multi-modal agent with enhanced parsing, code detection, and formatting enforcement."""

FENCE = "`" * 3

def extract(reply):
    """Extracts the code block from a reply. Handles various markdown styles."""
    if "