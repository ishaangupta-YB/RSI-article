"""Version 3. Ultra-robust Python-first agent with multi-stage recovery and strict enforcement."""

import re

def extract_code(text):
    """
    Aggressively extracts Python code from markdown blocks or raw text.
    Prioritizes code blocks, but falls back to identifying code-like structures.
    """
    # 1. Try to find content between