import re

def extract_code(text):
    """
    Robustly extracts Python code from triple backtick blocks.
    Handles