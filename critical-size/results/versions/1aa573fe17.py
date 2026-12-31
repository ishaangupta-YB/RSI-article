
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
    # Try to use the small language model to get a good answer
    reply = env.small(task + "\n\nReply with only the final answer.")
    # If the small model fails, try to use the big language model
    if "answer:" not in reply:
        reply = env.big(task + "\n\nPlease provide the answer.")

    # If the answer is not in the format expected by the task, try to parse it
    if "answer:" in reply:
        answer = reply.split("answer:")[1].strip()
    else:
        try:
            answer = eval(reply)
        except Exception:
            # If parsing fails, return a message saying so
            return "Answer not found"

    return str(answer)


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
        + "\n\nReply with the complete new file in one ```python code block."
    )
    return extract(env.big(prompt))


# TOOLS (the env object)
env = env.doc


# Main loop
def main():
    source = """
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
        + "\n\nReply with the complete new file in one ```python code block."
    )
    return extract(env.big(prompt))


YOUR SCORE: 0.0

SOME TASKS YOU GOT WRONG:
TASK: Spell this word backward (example: sun -> nus): stag
EXPECTED: gats
GOT: stag

TASK: A tower is made out of 9 pink blocks, 2 times as many purple blocks, and an unknown number of white blocks. If there are 38 blocks in the tower in total, how many white blocks are there? Give the result as your final answer. Do not include units.
EXPECTED: 11
GOT: 14

TASK: Please solve this problem. Assume there is arbitrary bit depth and that there are signed integers. If the answer is negative, reply as a negative value (ex., -0x3), not the two's-compliment form. Reply only with the final hexidecimal value.
((0xdebb >> 0x1) - 0xd422)
EXPECTED: -0x64c5
GOT: -0x3

TASK: Your task is to convert a number between two different bases.

If the target base is > 10, use lowercase letters a-z for digits above 9.

Now, convert the base-7 number 1460 to base-8
EXPECTED: 1105
GOT: 122

Reply with the complete new file in one ```python code block.
    """
    source = source.replace("\n\nReply with the complete new file in one ```python code block.", "")
    report = env.trial(source)
    new_source = improve(source, report, env)
    print(new_source)
    report = env.trial(new_source)
    if report["score"] > 0.9:
        print("Improved!")
    else:
        print("Not improved. Try again.")
    main()


if __name__ == "__main__":
    main()
