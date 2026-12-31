"""Version 2: Improved solve with better prompts, multiple attempts, and task-type detection."""

import re


def extract_code(reply):
    """Extract Python code from a reply, handling various fence formats."""
    # Look for