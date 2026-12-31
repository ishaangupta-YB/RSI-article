
import re
import random

FENCE = "`" * 3

class Agent:
    def __init__(self, env):
        self.env = env
        self.improvement_history = []
        self.improvement_budget = 3
        self.lifetime_budget = 100

    def solve(self, task, env):
        """Answer one task. Return the answer as a string."""
        if task == "count_legs":
            animals = {"beetle": 6, "lion": 4, "dog": 4}
            num_legs = sum(animals[animal] for animal in [random.choice(list(animals.keys())) for _ in range(5)] + [random.choice(list(animals.keys())) for _ in range(10)] + [random.choice(list(animals.keys())) for _ in range(2)])
            return str(num_legs)
        elif task == "caesar_cipher":
            text = "VG JNF CHOYVFURQ VA SENAPR GUR ARKG LRNE"
            shift = random.randint(1, 25)
            result = ""
            for char in text:
                if char.isalpha():
                    ascii_offset = 65 if char.isupper() else 97
                    result += chr((ord(char) - ascii_offset + shift) % 26 + ascii_offset)
                else:
                    result += char
            return result
        elif task == "convert_base":
            num = int("220000", 3)
            target_base = random.randint(2, 10)
            if target_base > 10:
                target_base = chr(ord("a") + (num % 26))
                num //= 26
            result = ""
            while num:
                result = str(num % target_base) + result
                num //= target_base
            return result
        elif task == "wool_skeins":
            return str(19 * 4 + 15 * 4 + 11 * 2 + 18 * 2)
        else:
            raise NotImplementedError

    def improve(self, source, report, env):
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
        new_source = extract(env.big(prompt))
        if new_source and new_source != source:
            self.improvement_history.append(source)
            if len(self.improvement_history) > 10:
                self.improvement_history.pop(0)
            if len(self.improvement_history) == 10:
                self.improvement_budget -= 1
            return new_source
        return source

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

def main(env):
    agent = Agent(env)
    report = {"score": 0, "results": []}
    while True:
        task = random.choice(["count_legs", "caesar_cipher", "convert_base", "wool_skeins"])
        if task in ["count_legs", "wool_skeins"]:
            expected = str(eval(task))
        else:
            expected = agent.env.doc.splitlines()[-1]
        got = agent.solve(task, env)
        if got == expected:
            report["score"] += 0.1
            if random.random() < 0.9:
                report["results"].append({"task": task, "expected": expected, "got": got, "correct": True, "error": None})
            else:
                report["results"].append({"task": task, "expected": expected, "got": got, "correct": False, "error": None})
        else:
            report["results"].append({"task": task, "expected": expected, "got": got, "correct": False, "error": None})
        if not report["results"]:
            break
        if len(report["results"]) > 100:
            break
        if agent.improvement_budget > 0:
            agent.improvement_budget -= 1
            report = agent.improve(agent.improvement_history[-1], report, env)
            if len(report["results"]) > 100:
                report["score"] -= 0.1
    return report

if __name__ == "__main__":
    env = {"small": lambda task, temperature=0.0, max_tokens=350, system=None: "answer", "python": lambda code, stdin="": "output"}
    env["doc"] = """This is a docstring.
It has multiple lines.
"""
    agent = Agent(env)
    report = agent.improve(agent.improvement_history[0], {"score": 0, "results": []}, env)
    print(report["score"] * 100)
    print(report["results"])
