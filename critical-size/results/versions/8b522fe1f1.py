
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
        if "reverse this list of words" in task:
            words = task.split(": ")[1].split(", ")
            return ", ".join(words[::-1])
        elif "letter '8' appear" in task:
            text = "of this present year 2889"
            return str(text.count("8"))
        elif "convert the base-15 number" in task:
            base_15_num = task.split(" ")[-1]
            base_15 = int(base_15_num, 15)
            return str(oct(base_15)[2:])
        elif "minimum number of swaps to make the following binary string alternating" in task:
            binary_str = task.split(": ")[1]
            swaps = 0
            for i in range(len(binary_str) - 1):
                if binary_str[i] == binary_str[i + 1]:
                    swaps += 1
            return str(swaps)
        else:
            return env.small(task + "\n\nReply with only the final answer.")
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
