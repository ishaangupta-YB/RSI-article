
def count_legs(animals):
    """Count the number of legs in total."""
    legs = 0
    for animal in animals:
        legs += 4
    return legs

def convert_base(num, base):
    """Convert a number between two different bases."""
    if base > 10:
        digits = []
        while num > 0:
            digits.append(str(num % base))
            num //= base
        return ''.join(digits[::-1])
    else:
        return str(num)

def knitted_wear(animals):
    """Susan is knitting winter wear for her 4 grandchildren. They're quadruplets, so they're all the same size. She wants to make a beanie, vest, hat, booties, and gloves for each of them. It takes 19 skeins of wool to make a beanie, 4 for a vest, 15 for a hat, 11 for a pair of booties, and 18 for a pair of gloves. How many skeins of wool will she need to buy? Give the result as your final answer. Do not include units."""
    num_legs = count_legs(animals)
    total_skeins = num_legs * 2 + (4 * 2 + 15 * 2 + 11 * 2 + 18 * 2)
    return total_skeins

report = {
    "score": 0.071,
    "results": [
        {"task": "Your task is to count how many legs there are in total when given a list of animals.",
         "expected": "78",
         "got": 10},
        {"task": "Now, how many legs are there in total if you have 5 beetles, 10 lions, 2 dogs?",
         "expected": "78",
         "got": 10},
        {"task": "Decrypt this Caesar cipher text: VG JNF CHOYVFURQ VA SENAPR GUR ARKG LRNE.",
         "expected": "IT WAS PUBLISHED IN FRANCE THE NEXT YEAR",
         "got": "GUR ARKG LRNE"},
        {"task": "Your task is to convert a number between two different bases.",
         "expected": "3000",
         "got": 220000},
        {"task": "Susan is knitting winter wear for her 4 grandchildren. They're quadruplets, so they're all the same size. She wants to make a beanie, vest, hat, booties, and gloves for each of them. It takes 19 skeins of wool to make a beanie, 4 for a vest, 15 for a hat, 11 for a pair of booties, and 18 for a pair of gloves. How many skeins of wool will she need to buy? Give the result as your final answer. Do not include units.",
         "expected": 268,
         "got": 140}
    ],
    "history": [
        "FENCE",
        "YOUR CURRENT FILE:\n" + knitted_wear(animals),
        "YOUR SCORE: " + str(report["score"]),
        "SOME TASKS YOU GOT WRONG:\n" + knitted_wear(animals),
        "Reply with the complete new file in one " + FENCE + "python code block.",
    ]
}
