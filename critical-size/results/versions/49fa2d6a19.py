
def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Break down the task into smaller parts
    parts = task.split("\n")
    task_type = parts[0].split(": ")[-1]

    if "arithmetic" in task_type:
        # Extract the numbers and operation from the task
        nums = [int(x) for x in parts[1].split() if x.isdigit()]
        operation = parts[1].split()[1]

        # Perform the operation
        if operation == "+":
            result = sum(nums)
        elif operation == "-":
            result = nums[0] - nums[1]
        elif operation == "*":
            result = nums[0] * nums[1]
        elif operation == "/":
            result = nums[0] / nums[1]

        return str(result)

    elif "binary" in task_type:
        # Convert the decimal number to binary and count the 1s
        num = int(parts[1].split()[-1])
        binary = bin(num)[2:]
        ones = binary.count("1")
        return str(ones)

    elif "dice" in task_type:
        # Calculate the probability of rolling a certain number with multiple dice
        rolls = parts[1].split(", ")
        target = int(parts[2].split()[-1])
        total_sides = sum(int(r.split("d")[-1]) for r in rolls)
        total_rolls = len(rolls)
        successful_outcomes = sum(int(r.split("d")[0]) for r in rolls)

        total_possible_outcomes = total_sides ** total_rolls
        successful_outcomes = sum(min(i, total_sides - i) for i in successful_outcomes)
        total_successful_outcomes = sum(successful_outcomes) * 2 ** (total_rolls - 1)

        probability = total_successful_outcomes / total_possible_outcomes
        return str(probability)

    elif "base" in task_type:
        # Convert a number from one base to another
        num = parts[1].split()[-1]
        from_base = int(parts[2].split()[0])
        to_base = int(parts[2].split()[-1])

        # Convert the number to decimal first
        decimal = int(num, from_base)

        # Convert the decimal number to the target base
        converted = str(decimal).lower()
        if to_base > 10:
            converted = converted.replace("10", "a").replace("11", "b").replace("12", "c").replace("13", "d").replace("14", "e").replace("15", "f")
        return converted

    else:
        # If the task type is not recognized, use the small model to generate a response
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
        + "\n\nReply with the complete new file in one " + "```python" + " code block."
    )
    return extract(env.big(prompt))
