
def count_legs(animals):
    total_legs = 0
    for animal in animals:
        if animal == 'flatworm':
            total_legs += 2
        elif animal == 'jellyfish':
            total_legs += 4
        elif animal == 'butterfly':
            total_legs += 6
        elif animal == 'dog':
            total_legs += 8
        elif animal == 'duck':
            total_legs += 10
        elif animal == 'cricket':
            total_legs += 12
        elif animal == 'tiger':
            total_legs += 16
        elif animal == 'cat':
            total_legs += 20
        elif animal == 'sheep':
            total_legs += 24
        elif animal == 'cockroach':
            total_legs += 28
        else:
            total_legs += 0
    return total_legs
