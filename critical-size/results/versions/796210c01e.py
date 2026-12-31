
"""Version 1, written by an agent. The agent may rewrite every line of this file, including improve()."""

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
    return env.small(task)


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


def test_env():
    task = "Spell this word backward (example: sun -> nus): tula"
    env = env.small(task + "\n\nReply with only the final answer.")
    print(solve(task, env))


def test_env2():
    task = "Given a binary string, return the minimum number of character swaps to make it alternating, or -1 if it is impossible."
    env = env.small(task + "\n\nReply with only the final answer.")
    print(solve(task, env))


def test_env3():
    task = "Richard scored 478 points in one game of tennis. William scored 6 more than 50% as many as Richard. How many points did Richard and William have in total?"
    env = env.small(task + "\n\nReply with only the final answer.")
    print(solve(task, env))


def test_env4():
    task = "Convert the base-11 number 20a to base-10"
    env = env.small(task + "\n\nReply with only the final answer.")
    print(solve(task, env))


def main():
    env = env.trial("test_env")
    source = improve(extract(env.doc), env.trial("test_env"), env)
    print(source)

if __name__ == "__main__":
    main()
