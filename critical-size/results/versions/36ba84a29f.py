"""Version 2: Robust code-writing agent.
Strategy:
- Ask the small model to write a short, correct Python program that prints EXACTLY the answer.
- Emphasize the required output FORMAT (fraction vs decimal, comma-separated list, etc.).
- Validate the code (compile + run). On failure, retry once with a cleaner prompt.
- If code never works, fall back to a direct small-model answer.
- Post-process numeric answers: if a fraction is requested, convert a decimal to a reduced fraction.
"""

import re
import math


FENCE = "`" * 3


def _compile_ok(code):
    try:
        compile(code, "code.py", "exec")
        return True
    except (SyntaxError, ValueError, IndentationError):
        return False


def extract_code(reply):
    """Extract a compilable Python program from a model reply."""
    if reply is None:
        return ""
    reply = reply.strip()
    candidates = []
    #