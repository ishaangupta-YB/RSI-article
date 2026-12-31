"""Version 2: self-improving solver. Adds deterministic handlers for common
verbatim-manipulation tasks (letter counts, list reversal, alternating binary
strings), improves the program-writing prompt, adds a repair loop for broken
programs, and hardens answer parsing."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try