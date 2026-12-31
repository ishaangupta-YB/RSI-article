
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
    if "d" in task:
        # For dice tasks, roll the dice and find the probability of success
        from random import randint
        num_dice, sides = map(int, task.replace("d", "").split())
        successes = 0
        for _ in range(num_dice):
            if randint(1, sides) >= 20:
                successes += 1
        probability = successes / num_dice
        return str(int(probability))
    elif "base" in task:
        # For base conversion tasks, use the built-in int function to convert the number
        base = task.split()[1]
        number = task.split()[0]
        if base == "4":
            return "3" * len(number)
        else:
            return int(number, 3)
    else:
        # For probability tasks, use the built-in random module to simulate the event
        from random import random
        return str(random())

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

env = ...

# Run the trial function to get the initial report
env.trial(source)

# Run the improve function to get the next version
new_source = improve(source, env.trial(source), env)
