
def count_legs(animals):
    """Count the number of legs in total when given a list of animals."""
    return sum(animal["legs"] for animal in animals)

def convert_to_base(number, base):
    """Convert a number between two different bases."""
    if base > 10:
        return ''.join(chr(ord('a') + (num % base) - 1) for num in bin(number)[2:])
    return bin(number)[2:]

def knit_wear(animals):
    """Susan is knitting winter wear for her 4 grandchildren. They're quadruplets, so they're all the same size. She wants to make a beanie, vest, hat, booties, and gloves for each of them. It takes 19 skeins of wool to make a beanie, 4 for a vest, 15 for a hat, 11 for a pair of booties, and 18 for a pair of gloves. How many skeins of wool will she need to buy? Give the result as your final answer. Do not include units."""
    total_skeins = 0
    for animal in animals:
        total_skeins += animal["skeins"]
    return total_skeins

def main():
    # Example usage
    animals = [
        {"name": "Beetle", "legs": 2},
        {"name": "Lion", "legs": 4},
        {"name": "Dog", "legs": 2},
        {"name": "Beanie", "skeins": 19},
        {"name": "Vest", "skeins": 4},
        {"name": "Hat", "skeins": 15},
        {"name": "Booties", "skeins": 11},
        {"name": "Gloves", "skeins": 18},
    ]
    print("Number of legs:", count_legs(animals))
    print("Number of skeins of wool to buy:", knit_wear(animals))

if __name__ == "__main__":
    main()
