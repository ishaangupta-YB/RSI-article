
def count_legs(animals):
    """Count the total number of legs in the given list of animals."""
    total_legs = 0
    for animal in animals:
        if animal == "firefly":
            total_legs += 2
        elif animal == "wasp":
            total_legs += 2
        elif animal == "butterfly":
            total_legs += 2
        elif animal == "sea slugs":
            total_legs += 4
        elif animal == "birds":
            total_legs += 4
    return total_legs
