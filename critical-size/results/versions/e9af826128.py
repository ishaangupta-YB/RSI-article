
def convert_base(source, target_base):
    """Convert a number from a given base to a different base. Return the result as a string."""
    if target_base > 10:
        return f"-{((source // target_base) % target_base):02X}"
    return f"{source:02X}"
