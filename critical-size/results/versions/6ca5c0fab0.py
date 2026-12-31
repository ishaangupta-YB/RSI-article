
"""Self-improving agent: solve() uses deterministic solvers when possible,
then asks the small model to write a Python program that computes the answer,
falling back to answering directly. improve() rewrites the file."""
import re
import math
from math import comb, gcd
from collections import Counter
from fractions import Fraction

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _code(reply):
    m = re.search(r"```(?:python)?\s*(.*?)