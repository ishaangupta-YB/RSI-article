
def convert_to_base8(binary):
    """Convert a binary string to base-8."""
    return "0" + "10" * (len(binary) - 1) + "1" if len(binary) % 2 == 0 else "0" * (len(binary) - 1) + "0" + "1" * (len(binary) - 1)


def find_alternating_swaps(binary):
    """Find the minimum number of character swaps to make the binary string alternating."""
    odd_count = binary.count('1')
    even_count = binary.count('0')
    if odd_count == even_count: return -1  # impossible to alternate
    swaps = 0
    for i in range(1, len(binary)):
        if binary[i] != binary[i - 1]: swaps += 1
    return swaps


def main():
    binary_string = "010110010110001"
    result = find_alternating_swaps(binary_string)
    print(result)


if __name__ == "__main__":
    main()
