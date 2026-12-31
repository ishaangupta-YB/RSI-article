"""Version 3. Ultra-robust Python-first agent with aggressive code extraction and multi-stage error recovery."""

import re

def extract_code(text):
    """
    Aggressively extracts Python code from markdown blocks or raw text.
    """
    # 1. Try to find content between