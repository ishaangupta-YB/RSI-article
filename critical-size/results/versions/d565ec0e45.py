
"""Version 3: Robust code extraction, better prompts, verification, and fallbacks."""

import re
import string

FENCE = "`" * 3


def _clean_code(reply):
    """Extract runnable Python from a model reply. Return best candidate or ''."""
    candidates = []
    # Try to find fenced code blocks
    for m in re.finditer(r"