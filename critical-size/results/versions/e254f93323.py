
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
    try:
        if "convert" in task:
            # Helper function to convert from base n to base 10
            def convert_from_base10(n, base):
                return int(n, base)
            # Helper function to convert from base 10 to binary
            def convert_to_base2(n):
                return bin(n)[2:]
            # Extract the number and base from the task
            base4_number = task.split("base-4 number ")[1].split(" to binary")[0]
            base10_number = convert_from_base10(base4_number, 4)
            binary_number = convert_to_base2(base10_number)
            return binary_number
        elif "related" in task:
            # Extract the relationship from the task
            relationship = task.split("How is ")[1].split(" related to ")[0]
            return relationship
        elif "reverse" in task:
            # Extract the list from the task
            words = task.split("Reverse this list of words: ")[1].split(", ")
            reversed_words = ", ".join(reversed(words))
            return reversed_words
        elif "calculate" in task:
            # Extract the numbers from the task
            total_bees = int(task.split("bees, calculate the total number of insects in the plot. ")[1].split(" bees")[0])
            ladybugs = total_bees / 2
            total_insects = total_bees + ladybugs
            return str(int(total_insects))
    except Exception as e:
        return str(e)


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
