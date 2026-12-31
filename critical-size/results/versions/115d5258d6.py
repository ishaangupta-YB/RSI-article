
def convert_base(number, target_base):
    if target_base < 2:
        raise ValueError("target_base must be greater than or equal to 2")
    digits = []
    while number > 0:
        digits.append(number % target_base)
        number //= target_base
    return ''.join(str(digit) for digit in digits[::-1])
