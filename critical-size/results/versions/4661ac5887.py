"""
Version 3. Improved solve() with advanced task classification, 
robust code/answer extraction, and multi-stage verification.
"""

import re

def extract_code(text):
    """Extremely robust extraction of Python code from markdown or raw text."""
    if not text:
        return None
    
    # 1. Try to find standard markdown code blocks
    # Look for