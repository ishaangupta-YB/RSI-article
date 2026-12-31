FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Robust extraction logic using regex to find python blocks
    import re
    # Match 