
import random

def count_legs(animals):
    total_legs = 0
    for animal in animals:
        legs = sum(random.randint(1, 6) for _ in range(10))
        total_legs += legs
    return total_legs
