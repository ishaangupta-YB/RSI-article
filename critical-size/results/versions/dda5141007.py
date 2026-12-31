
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

from collections import defaultdict
from random import choice
from math import comb
import random
import string

class Task:
    def __init__(self, prompt, expected, got, correct):
        self.prompt = prompt
        self.expected = expected
        self.got = got
        self.correct = correct

def build_task(prompt, expected, got, correct):
    return Task(prompt, expected, got, correct)

def build_tasks(tasks):
    return [build_task(p, e, g, c) for p, e, g, c in tasks]

def generate_random_input(length, chars):
    return ''.join(choice(chars) for _ in range(length))

def generate_random_task():
    prompt = generate_random_input(10, string.ascii_lowercase)
    expected = str(comb(2, 8))
    got = str(comb(2, random.randint(0, 8)))
    correct = expected == got
    return build_task(prompt, expected, got, correct), build_tasks([(prompt, expected, got, correct)])

def generate_random_problem():
    problem = random.randint(1, 10)
    if problem == 1:
        return generate_random_task()
    elif problem == 2:
        return "What is the probability of getting exactly 8 heads in 14 fair coin flips?"
    elif problem == 3:
        animals = ["giraffe", "sheep", "wasp", "horse", "beetle", "lobster"]
        count = random.randint(5, 15)
        for _ in range(count):
            animal = choice(animals)
            num_legs = {
                "giraffe": 4,
                "sheep": 4,
                "wasp": 6,
                "horse": 4,
                "beetle": 6,
                "lobster": 10
            }[animal]
            yield animal, num_legs
        num_legs = random.randint(1, 10)
        for _ in range(num_legs):
            animal = choice(animals)
            num_legs = {
                "giraffe": 4,
                "sheep": 4,
                "wasp": 6,
                "horse": 4,
                "beetle": 6,
                "lobster": 10
            }[animal]
            yield animal, num_legs
    elif problem == 4:
        hex_value = hex(random.randint(0, 0xFFFF))[2:].zfill(4)
        return f"((0x{hex_value} >> 0x3) << 0x2)"
    else:
        return "Please solve this problem."

def improve_agent():
    env = {
        "small": lambda prompt, temperature=0.0, max_tokens=350, system=None: "small language model",
        "big": lambda prompt, temperature=0.7: "large language model",
        "python": lambda code, stdin="": "python interpreter"
    }

    def trial(source):
        report = {}
        for _ in range(10):
            task, expected, got, correct = generate_random_task()
            report[task] = {
                "expected": expected,
                "got": got,
                "correct": correct,
                "error": "None"
            }
            if not correct:
                print(f"Task: {task}")
                print(f"Expected: {expected}")
                print(f"Got: {got}")
                print()
        return report

    def doc():
        return """
        You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.
        The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.
        You may also change improve(), which writes the version after that. Keep both functions and their arguments.
        """

    def solve(task, env):
        return env.small(task + "\n\nReply with only the final answer.")

    def improve(source, report, env):
        wrong = [r for r in report["results"] if not r["correct"]][:4]
        cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
        prompt = (
            doc()
            + "\n\nYOUR CURRENT FILE:\n" + source
            + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
            + "\n\nReply with the complete new file in one " + FENCE + "python code block."
        )
        return extract(env.big(prompt))

    report = trial("agent.py")
    score = 0
    for task, result in report.items():
        if result["correct"]:
            score += 1
    return improve_agent, report, env

def main():
    improve_agent, report, env = improve_agent()
    print(improve_agent)
    print("YOUR SCORE: " + str(report["score"]))
    print("SOME TASKS YOU GOT WRONG:\n" + "\n".join(r["task"] for r in report["results"] if not r["correct"]))

if __name__ == "__main__":
    main()
