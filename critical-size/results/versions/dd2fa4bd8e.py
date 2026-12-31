
import sys

def convert_base(number, base):
    if base > 10:
        return ""
    result = ""
    while number > 0:
        remainder = number % base
        result = str(remainder) + result
        number //= base
    return result

def main():
    # Example usage
    number = sys.argv[1]
    base = int(sys.argv[2])
    result = convert_base(number, base)
    print(result)

if __name__ == "__main__":
    main()
