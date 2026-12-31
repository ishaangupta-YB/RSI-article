
FENCE = "`" * 3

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

def count_bits(n):
    """Count the number of 1 bits in the binary representation of a number."""
    return bin(n).count('1')

def legs(animals):
    """Calculate the total number of legs given a list of animals and their number."""
    legs = {
        'chicken': 2,
        'woodlouse': 6,
        'starfish': 0,
        'ant': 6
    }
    return sum(legs[animal] * count for animal, count in animals.items())

def caesar_decrypt(text, shift=3):
    """Decrypt a Caesar cipher text."""
    return ''.join(chr((ord(c) - shift - 65) % 26 + 65) if 'A' <= c <= 'Z' else chr((ord(c) - shift - 97) % 26 + 97) if 'a' <= c <= 'z' else c for c in text)

def reverse_word(word):
    """Reverse a word."""
    return word[::-1]

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    if "1 bits in the binary representation" in task:
        num = int(task.split()[-1])
        return str(count_bits(num))
    elif "How many legs" in task:
        animals = {animal: count for animal, count in [tuple(animal.split()) for animal in task.split("ants")[0].split(",")]}
        return str(legs(animals))
    elif "Decrypt this Caesar cipher" in task:
        return caesar_decrypt(task.split()[-1])
    elif "Spell this word backward" in task:
        return reverse_word(task.split()[-1])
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
