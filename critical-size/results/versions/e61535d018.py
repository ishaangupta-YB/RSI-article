"""Version 5. Improved extraction, multi-step verification, and robust parsing."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    python_blocks = re.findall(r"