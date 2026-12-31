
"""Version 2: Stronger general method.
- Always try to have the small model WRITE runnable Python, then execute it.
- Robust direct solvers for common task types (counts, legs, swaps, dice, caesar, relationships).
- Better relationship/gender inference.
"""

import re
from math import gcd
from itertools import product

FENCE = "`" * 3

# ---------- small utilities ----------

def _clean_code(code):
    """Strip markdown fences and leading imports noise from a code block."""
    code = code.strip()
    # remove a single pair of fences if present
    m = re.search(r'```(?:python)?\s*(.*?)