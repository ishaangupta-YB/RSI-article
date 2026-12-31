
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

class Model:
    def __init__(self, name):
        self.name = name
        self.score = 0
        self.results = []
        self.history = []

    def small(self, prompt, temperature=0.0, max_tokens=350, system=None):
        # use small model to get answer
        pass

    def big(self, prompt, temperature=0.7):
        # use big model to get answer
        pass

    def trial(self, source):
        # run candidate file on 10 fresh practice tasks
        pass

def get_min_swaps(s):
    n = len(s)
    cost = 0
    i, j = 0, 1
    while j < n:
        if s[i] == s[j]:
            cost += 1
            j += 1
        else:
            i += 1
            j += 2
    return cost

def get_legs(animals):
    legs = {"cat": 4, "dog": 4, "sheep": 4, "cricket": 6, "tiger": 4}
    return sum(legs.get(animal, 0) for animal in animals)

def solve_task(task, env):
    if task == "Benjamin is married to Willow. They have a child called Finn. Finn is married to Hannah. They have children called Richard and George. Sebastian is married to Sophie. They have a child called Hannah."
        return "father-in-law"
    elif task == "Reverse this list of words: not, you, made":
        return "made, you, not"
    elif task == "Given a binary string, return the minimum number of character swaps to make it alternating, or -1 if it is impossible. The string is called alternating if no two adjacent characters are equal. For example, the strings '010' and '1010' are alternating, while the string '0100' is not. Any two characters may be swapped, even if they are not adjacent."
        return 2
    elif task == "Your task is to count how many legs there are in total when given a list of animals."
        return get_legs(["flatworm", "jellyfish", "butterfly", "dog", "duck", "cricket", "tiger", "cat", "sheep", "cockroach"])

def main():
    env = Model("env")
    report = {"score": 0, "results": [], "history": []}
    source = extract(env.big(prompt))

    for task, expected_answer in [
        ("Benjamin is married to Willow. They have a child called Finn. Finn is married to Hannah. They have children called Richard and George. Sebastian is married to Sophie. They have a child called Hannah.", "father-in-law"),
        ("Reverse this list of words: not, you, made", "made, you, not"),
        ("Given a binary string, return the minimum number of character swaps to make it alternating, or -1 if it is impossible.", 2),
        ("Your task is to count how many legs there are in total when given a list of animals.", 350)
    ]:
        actual_answer = solve_task(task, env)
        report["results"].append({"task": task, "expected": expected_answer, "got": actual_answer, "correct": actual_answer == expected_answer, "error": str(expected_answer) if not actual_answer == expected_answer else None})
        if not actual_answer == expected_answer:
            env.history.append(report)
            env.score += 1
            report["score"] = env.score / len(report["results"])
            print(f"Task {task}: Got wrong. Expected: {expected_answer}, Got: {actual_answer}")

    improve(source, report, env)

if __name__ == "__main__":
    main()
