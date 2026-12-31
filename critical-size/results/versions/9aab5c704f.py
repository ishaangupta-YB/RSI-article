
def base11_to_base10(number):
    """Convert a binary string to a decimal number."""
    return int(number, 2)


def base10_to_base11(number):
    """Convert a decimal number to a binary string."""
    return bin(number)[2:]


def convert_base(number, source, target_base):
    """Convert a number from one base to another."""
    if target_base == 10:
        return number
    elif source == "binary":
        return base11_to_base10(number)
    elif target_base == "decimal":
        return base10_to_base10(number)
    elif target_base == "hexadecimal":
        return hex(number)[2:]
    elif target_base == "base2":
        return int(number, 2)
    elif target_base == "base3":
        return int(number, 3)
    elif target_base == "base4":
        return int(number, 4)
    elif target_base == "base5":
        return int(number, 5)
    elif target_base == "base6":
        return int(number, 6)
    elif target_base == "base7":
        return int(number, 7)
    elif target_base == "base8":
        return int(number, 8)
    elif target_base == "base9":
        return int(number, 9)
    else:
        raise ValueError(f"Unsupported base: {target_base}")
