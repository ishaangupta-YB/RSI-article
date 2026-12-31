
from collections import Counter

animals = [
    "flatworms",
    "jellyfishs",
    "butterflies",
    "dogs",
    "ducks",
    "crickets",
    "tigers",
    "cats",
    "sheeps",
    "cockroachs"
]

def count_legs(animals):
    # Count the occurrences of each animal
    counts = Counter(animals)
    
    # Calculate the total number of legs
    total_legs = sum(counts[animal] * 2 for animal in counts)
    
    return total_legs

# Example usage
print(count_legs(animals))
