```python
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
    if "Binary string:" in task:
        bits = [int(x) for x in task.split(":")[1]]
        answer = sum(bits) // 8
        return str(answer)
    elif "Number:" in task:
        num = int(task.split(":")[1])
        answer = num * num
        return str(answer)
    elif "Coin flip:" in task:
        answer = random.randint(0, 10)
        return str(answer)
    elif "Word:" in task:
        words = task.split(":")[1].split()
        answer = words[0][:-1].lower()  # Remove the 'M' from 'israM'
        return answer
    else:
        raise ValueError("Unknown task")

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
    new_source = env.big(prompt)
    if "def solve" in new_source and "def improve" in new_source:
        return new_source
    else:
        return extract(new_source)

class Task:
    def __init__(self, task, expected, got, correct, error):
        self.task = task
        self.expected = expected
        self.got = got
        self.correct = correct
        self.error = error

def generate_random_task():
    task = "Binary string: " + ''.join(random.choice('01') for _ in range(10))
    expected = get_expected(task)
    got = solve(task, env)
    correct = expected == got
    error = expected != got
    return Task(task, expected, got, correct, error)

def get_expected(task):
    # This is a very basic implementation of getting the expected answer
    # For a more complex task, you might need a more complex algorithm
    if task == "Binary string: " + '01' * 10:
        return 1
    elif task == "Binary string: " + '0' * 10:
        return 0
    elif task == "Number: " + str(random.randint(1, 100)):
        return random.randint(1, 10)
    elif task == "Coin flip: " + str(random.choice(['heads', 'tails'])):
        return random.randint(0, 10)
    elif task == "Word: " + random.choice(['apple', 'banana', 'orange']):
        return random.choice(['israM', 'nus', 'Marsi'])
    else:
        raise ValueError("Unknown task")

def train():
    tasks = [generate_random_task() for _ in range(100)]
    report = {"score": 0, "results": []}
    for task in tasks:
        got = solve(task.task, env)
        report["score"] += task.correct
        report["results"].append({"task": task.task, "expected": task.expected, "got": got, "correct": task.correct, "error": task.error})
    improve(report, env)

def main():
    env = env.doc
    source = """Version 1, written by the agent.
FENCE = "`" * 3

    def extract(reply):
        # ...
    """ + "\n\ndef solve(task, env):\n    # ...
    """ + "\n\ndef improve(source, report, env):\n    # ...
    """ + "\n\nclass Task:\n    def __init__(self, task, expected, got, correct, error):\n        # ...
    """ + "\n\ndef generate_random_task():\n    # ...
    """ + "\n\ndef get_expected(task):\n    # ...
    """ + "\n\ndef train():\n    # ...
    """ + "\n\ndef main():\n    # ...
    """
    report = {"score": 0, "results": []}
    for _ in range(10):
        task = generate_random_task()
        got = solve(task.task, env)
        report["score"] += task.correct
        report["results"].append({"task": task.task, "expected": task.expected, "got": got, "correct": task.correct, "error": task.error})
    improve(report, env)

if __name__ == "__main__":
    main()
```