
"""Version 2: Self-improving agent with robust Python-based solving."""

import re
import json

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without language tag
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
    blocks = []
    if len(parts) > 1:
        full = (FENCE + "python").join(parts)
        blocks.append(full.rsplit(FENCE, 1)[0])
    for p in parts:
        blocks.append(p.split(FENCE, 1)[0])
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    if blocks:
        return blocks[0]
    raise ValueError("no valid file")


def extract_code(response):
    """Extract Python code from a response."""
    # Look for 