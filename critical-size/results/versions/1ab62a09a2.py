
import sys
from collections import defaultdict

def process_dice(dice):
    """Process a list of dice rolls."""
    dice = [int(d) for d in dice]
    dice.sort()
    return dice

def roll_dice(dice):
    """Roll a single dice roll."""
    return random.choice(dice)

def calculate_odds(dice, target_base):
    """Calculate the odds of rolling a given number between two different bases."""
    odds = defaultdict(int)
    for i in range(1, target_base + 1):
        odds[i] = sum(1 for j in dice if j >= i)
    return odds

def main():
    if len(sys.argv) != 4:
        print("Usage: python improve.py <dice string> <target_base> <result>")
        return

    dice_string = sys.argv[1]
    target_base = int(sys.argv[2])
    result = sys.argv[3]

    dice = process_dice(dice_string.split(","))
    result = result.strip()

    dice = roll_dice(dice)

    odds = calculate_odds(dice, target_base)
    result = result.format(**odds)

    print(result)

if __name__ == "__main__":
    main()
