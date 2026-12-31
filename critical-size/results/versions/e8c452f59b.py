
FENCE = "`" * 3

import random
import string
from math import comb

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Added a try-except block to handle cases where the model's response is not a number
    try:
        response = env.small(task + "\n\nReply with only the final answer.")
        return str(float(response))
    except ValueError:
        return response

def caesar_decrypt(text):
    """Decrypt a Caesar cipher text. Assumes a shift of 3."""
    return ''.join([chr((ord(c) - 3 - 65) % 26 + 65) if 'A' <= c <= 'Z' else chr((ord(c) - 3 - 97) % 26 + 97) if 'a' <= c <= 'z' else c for c in text])

def base_convert(n, b_in, b_out):
    """Convert a number between two different bases."""
    digits = string.digits + string.ascii_lowercase
    result = ""
    while n:
        n, i = divmod(n, b_in)
        result = digits[i] + result
    return result.zfill(b_out)

def roll_dice(dice_notation):
    """Roll some dice and return the total."""
    rolls = [int(x) for x in dice_notation.split('d') if x]
    return sum(random.randint(1, y) for y in rolls)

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
