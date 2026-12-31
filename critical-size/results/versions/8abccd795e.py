"""Version 2: Improved agent with better code extraction, verification, and fallback strategies."""

import re
import math
import string


def extract_code(reply):
    """Extract Python code from a reply, handling various fence formats."""
    # Try to find code blocks with