"""Version 3. Ultra-robust Python-first agent with aggressive code extraction and multi-stage error recovery."""

import re

def extract_code(text):
    """
    Aggressively extracts Python code from a response.
    Prioritizes markdown blocks, then looks for common code patterns.
    """
    # 1. Try to find content between