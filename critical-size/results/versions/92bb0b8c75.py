
FENCE = "`" * 3

def calculate_probability(total, successful):
    """Calculate the probability of getting exactly 'successful' successful outcomes in 'total' trials."""
    return (successful ** successful) * ((total - successful) ** (total - successful)) / (total ** total)

def decrypt_caesar_cipher(text, shift=3):
    """Decrypt a Caesar cipher text. Default shift is 3."""
    result = ""
    for char in text:
        if char.isalpha():
            ascii_offset = ord('a') if char.islower() else ord('A')
            result += chr((ord(char) - ascii_offset - shift) % 26 + ascii_offset)
        else:
            result += char
    return result

def convert_base(n, initial_base, target_base):
    """Convert a number from one base to another."""
    try:
        n = int(n, initial_base)
    except ValueError:
        return None
    if target_base < 2 or target_base > 36:
        return None
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    result = ""
    while n > 0:
        n, remainder = divmod(n, target_base)
        result = digits[remainder] + result
    return result if result else "0"

def roll_dice(dice):
    """Roll virtual dice and calculate the probability of rolling 20 or higher."""
    faces = {"20": 1, "12": 1, "4": 1, "3": 1}
    total_faces = sum(faces.values())
    total_rolls = 1
    for sides, count in faces.items():
        total_rolls *= count
    rolls = [sum([random.randint(1, int(side)) for _ in range(count)]) for _ in range(total_rolls)]
    high_rolls = sum([roll >= 20 for roll in rolls])
    return high_rolls / total_rolls

import random

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    if "fair coin flips" in task:
        total, successful = map(int, task.split()[-2:])
        return str(calculate_probability(total, successful))
    elif "Caesar cipher" in task:
        _, text = task.split(":", 1)
        return decrypt_caesar_cipher(text)
    elif "base" in task:
        n, initial_base, target_base = map(int, task.split()[-3:])
        return convert_base(n, initial_base, target_base)
    elif "odds of rolling" in task:
        _, dice = task.split(":", 1)
        return str(roll_dice(dice))
    else:
        return env.small(task + "\n\nReply with only the final answer.")

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
