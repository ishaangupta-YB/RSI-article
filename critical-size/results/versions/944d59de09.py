"""Version 2: Better task-type-aware prompting, deterministic code runs, and a strong
direct-answer fallback with worked examples. Prioritizes CORRECT code over fast code."""

import re
import math
from fractions import Fraction

FENCE = "`" * 3


def _compile(code):
    try:
        compile(code, "code.py", "exec")
        return True
    except Exception:
        return False


def extract_code(reply):
    """Extract a runnable Python program from a reply (handles many fence styles)."""
    if not reply:
        return ""
    # 1) fenced blocks: