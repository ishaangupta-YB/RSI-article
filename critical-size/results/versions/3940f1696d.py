"""Version 3. Ultra-robust Python-first agent with aggressive extraction and multi-stage error recovery."""

import re

def extract_code(text):
    """
    Aggressively extracts Python code. 
    Prioritizes markdown blocks, then looks for code patterns in the whole text.
    """
    # 1. Try to find content between