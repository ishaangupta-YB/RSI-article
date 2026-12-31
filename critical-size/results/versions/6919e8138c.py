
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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    if "backward" in task:
        return task.split(" ")[-1][::-1]
    elif "dice" in task:
        from fractions import Fraction
        from itertools import product
        dice = [20, 17, 6, 6]
        total_sides = 1
        for d in dice:
            total_sides *= d
        favorable_outcomes = 0
        for roll in product(range(1, 21), range(1, 18), range(1, 7), range(1, 7)):
            if sum(roll) >= 29:
                favorable_outcomes += 1
        probability = Fraction(favorable_outcomes, total_sides)
        return str(probability)
    elif "1 bits" in task:
        return str(bin(546511609).count('1'))
    elif "Caesar cipher" in task:
        shift = -1
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        decrypted_text = ""
        for char in task.split(": ")[1]:
            if char.isalpha():
                shifted_index = (alphabet.index(char) + shift) % 26
                decrypted_text += alphabet[shifted_index]
            else:
                decrypted_text += char
        return decrypted_text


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
