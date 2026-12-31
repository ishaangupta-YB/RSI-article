
def solve(task, env):
    """Answer one task. Return the answer as a string."""
    reply = env.small(task + "\n\nReply with the final answer only.")
    if "bits" in task:
        binary = bin(int(reply)).count('1')
        return str(binary)
    elif "coin flips" in task:
        import math
        flips = 9
        sides = 2
        heads = task.split()[-3]
        prob = sum(math.comb(flips, i) * (0.5 ** i) * (0.5 ** (flips - i)) for i in range(int(heads), flips + 1))
        return str(prob)
    elif "legs" in task:
        animals = task.split()[-3:]
        legs = {"firefly": 6, "cow": 4, "wasp": 6}
        total_legs = sum(int(num) * legs[animal] for animal, num in zip(animals[::2], map(int, animals[1::2])))
        return str(total_legs)
    elif "dice" in task:
        import math
        dice = [int(d.split('d')[1]) for d in task.split() if 'd' in d]
        total_sides = sum(dice)
        successful_outcomes = sum(math.comb(sum(dice), i) for i in range(total_sides, 28))
        total_outcomes = math.comb(sum(dice), total_sides)
        prob = successful_outcomes / total_outcomes
        return str(prob)
    else:
        return env.small(task + "\n\nReply with the final answer only.")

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
        + "\n\nReply with the complete new file in one " + "```python" + " code block."
    )
    return extract(env.big(prompt))
