
"""Version 1, improved by self-supervised learning. The agent may rewrite every line of this file, including improve()."""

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
    # Use the small model to generate code
    code = env.small(task + "\n\nReply with only the final answer.")
    # Run the generated code and return its output
    return env.python(code, stdin="").get("stdout", "")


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
    # Use the big model to generate the new file
    new_file = extract(env.big(prompt))
    # Run the new file on some practice tasks and get a report
    report = env.trial(new_file)
    # If the new file does not improve the score, fall back to a simple improvement strategy
    if report["score"] <= report["history"][-1]["score"]:
        prompt = (
            "You are an agent that improves itself. Your whole program is one Python file. Rewrite solve() so that it gets more tasks right.\n"
            "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
            "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
            + env.doc
            + "\n\nYOUR CURRENT FILE:\n" + source
            + "\n\nYOUR SCORE: " + str(report["score"])
            + "\n\nReply with the complete new file in one " + FENCE + "python code block."
        )
        new_file = extract(env.big(prompt))
    return new_file
