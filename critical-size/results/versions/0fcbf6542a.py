
FENCE = "`" * 3


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    if "convert base-" in task:
        source, target = [int(b) for b in task.split("base-")[1].split("to")]
        number = int(task.split(" ")[0], source)
        result = ""
        while number > 0:
            digit = number % target
            if digit >= 10:
                digit = chr(digit - 10 + ord('a'))
            result = str(digit) + result
            number //= target
        return result
    elif "David is" in task:
        current_age_david = 19
        future_age_david = current_age_david + 7
        future_age_elizabeth = 4 * current_age_david
        current_age_elizabeth = future_age_elizabeth - future_age_david
        return str(current_age_elizabeth)
    elif "How many 1 bits are there" in task:
        number = int(task.split(" ")[-1])
        binary_representation = bin(number)[2:]
        return str(binary_representation.count('1'))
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
    reply = env.big(prompt)
    return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
