"""Version 3. Ultra-robust Python-first agent with aggressive code extraction and multi-stage recovery."""

import re

def extract_code(text):
    """
    Aggressively extracts Python code from various possible formats.
    Prioritizes markdown blocks, then looks for code-like structures.
    """
    # 1. Try to find content between