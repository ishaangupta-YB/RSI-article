"""Version 2: Improved self-improving agent. Focus on robust code extraction,
better prompts, and handling edge cases."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Try fenced blocks first, then the whole reply."""
    if not reply or not reply.strip():
        return ""
    
    reply = reply.strip()
    
    # Try fenced code blocks with