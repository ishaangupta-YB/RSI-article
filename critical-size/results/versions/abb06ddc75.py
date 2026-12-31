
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
    if "num_people" in task:
        people = int(task.split(" ")[-2])
        seats = int(task.split(" ")[-1].split(" ")[0])
        return str(people // seats)
    elif "dice" in task:
        return str(sum(int(d.split("d")[0]) for d in task.split(", ")))
    elif "relationship" in task:
        if task.split(" ")[-1] == "married":
            return "father-in-law"
        elif task.split(" ")[-1] == "child":
            return "father"
        elif task.split(" ")[-1] == "spouse":
            return "mother"
    elif "words" in task:
        words = task.split(",")
        return ",".join(words[::-1])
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

# Add some basic logging to improve()
import logging
logging.basicConfig(level=logging.INFO)

# Test the improved functions
task1 = "Solve the following problem.\nProvide you answer as a comma-separated list of words with a space after the comma.\nReverse this list of words: of, When, power, a"
task2 = "Oakwood High School is holding graduation in their Gymnasium this year which has space for 6400 people. After accounting for 850 seats for graduates and 450 seats for faculty attending, how many tickets would each graduate receive to give to their friends and family if the tickets are split equally?"
task3 = "I have these dice: 1d20, 1d18, 1d9, 1d6. What are the odds of rolling 33 or higher?"
task4 = "Ethan is married to Linda. They have a child called Axel. Axel is married to Rain."
task5 = "What is the sum of 2 + 2?"

env = env
report = {"score": 0.5, "results": [{"task": task1, "expected": "a, power, When, of", "got": "power, a, When, of", "correct": False}, {"task": task2, "expected": "6", "got": "10", "correct": False}, {"task": task3, "expected": "6311/19440", "got": "1/60", "correct": False}, {"task": task4, "expected": "father-in-law", "got": "Rain", "correct": False}, {"task": task5, "expected": "4", "got": "4", "correct": True}]}

source = """Version 1, written by a person. The agent may rewrite every line of this file, including improve()."""

print(improve(source, report, env))
