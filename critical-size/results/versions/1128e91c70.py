
import random

def count_legs(animals):
    counts = {animal: 0 for animal in animals}
    for animal in animals:
        if animal == 'firefly':
            counts['firefly'] += 1
        elif animal == 'cow':
            counts['cow'] += 1
        elif animal == 'wasp':
            counts['wasp'] += 1
    return sum(counts.values())

def main():
    animals = ['firefly', 'cow', 'wasp']
    result = count_legs(animals)
    print(result)

if __name__ == "__main__":
    main()
