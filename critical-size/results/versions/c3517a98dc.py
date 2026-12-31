"""Version 4. Enhanced robust solver with multi-stage logic, strict Python enforcement, and specialized refinement."""

import re

def extract_code(text):
    """Extracts the first Python code block from a string using multiple patterns."""
    # Try standard markdown python block
    pattern = r"