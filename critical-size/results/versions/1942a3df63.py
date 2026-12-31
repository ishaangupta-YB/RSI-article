"""Version 2, self-improved. Focus: robust code extraction, better prompts, validation, and fallback strategies."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Try fenced blocks first, then the whole reply."""
    if not reply:
        return None
    
    reply = reply.strip()
    
    # Try fenced code blocks
    # Look for