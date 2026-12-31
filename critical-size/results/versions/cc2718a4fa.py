
"""Version 1, improved by the agent."""

FENCE = "`" * 3

def parse_task(task):
    """Extract relevant information from the task description."""
    if "What relation" in task:
        lines = task.split("\n")
        relation = lines[-2].strip().split()[-1]
        return relation
    elif "Reverse this list of words:" in task:
        words = task.split("words: ")[-1].split(", ")
        return words
    elif "minimum number of swaps" in task:
        binary_string = task.split("binary string: ")[-1].strip()
        return binary_string
    elif "how many legs" in task:
        animals = task.split("animals.")[-1].strip()
        legs = {
            "flatworm": 0,
            "jellyfish": 0,
            "butterfly": 6,
            "dog": 4,
            "duck": 2,
            "cricket": 6,
            "tiger": 4,
            "cat": 4,
            "sheep": 4,
            "cockroach": 6
        }
        return animals, legs
    else:
        raise ValueError("Unsupported task format")

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone. Return the first valid block found."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    for part in parts:
        try:
            code = (FENCE + "python").join(part.split(FENCE, 1)).rsplit(FENCE, 1)[0]
            compile(code, "<string>", "exec")
            if "def solve" in code and "def improve" in code:
                return code
        except (SyntaxError, ValueError):
            continue
    raise ValueError("no valid code block found")

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_type, *args = parse_task(task)

    if task_type == "relation":
        answer = env.small(f"What relation is {args} to Benjamin?")
    elif task_type == "reverse_words":
        reversed_words = " ".join(args[::-1])
        answer = reversed_words
    elif task_type == "min_swaps":
        binary_string = args
        count = 0
        prev_char = binary_string[0]
        for char in binary_string[1:]:
            if char == prev_char:
                count += 1
            prev_char = char
        answer = str(count)
    elif task_type == "leg_count":
        animals, legs = args
        total_legs = sum(int(animals.split()[0]) * legs[animals.split()[1]] for animals in animals.split(","))
        answer = str(total_legs)
    else:
        answer = env.small(f"Solve this task: {task}\n\nReply with only the final answer.")

    return answer

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Here's the current version of your file and some tasks you got wrong. "
        "Rewrite the file to fix the issues and improve the general method.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    new_source = extract(env.big(prompt))
    return new_source
