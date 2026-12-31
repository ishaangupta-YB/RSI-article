"""Version 3. Ultra-robust Python-first agent with strict logic enforcement and multi-stage error recovery."""

import re

def extract_code(text):
    """Extracts Python code from markdown blocks or raw text with high aggression."""
    # 1. Try to find content between