
"""Version 1, written by the agent."""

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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))


def get_diffs(source, report):
    """Get the differences between the source and the expected outputs."""
    wrong = [r for r in report["results"] if not r["correct"]]
    for r in wrong:
        yield r["task"], r["expected"], r["got"], r["correct"], r["error"]


def improve_source(source, report):
    """Improve the source code based on the report."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    diffs = list(get_diffs(source, report))
    if not diffs:
        return source
    prompt = (
        "The agent found the following issues:\n"
        + "\n".join(f"- {d[0]}: Expected {d[1]} but got {d[2]} (Error: {d[4]})" for d in diffs)
    )
    return extract(env.big(prompt))


def solve_task(task, env):
    """Solve a task and return the answer."""
    # Try to solve the task using the small language model
    try:
        return env.small(task + "\n\nReply with only the final answer.")
    except Exception:
        # If the small language model fails, try to solve the task using the Python interpreter
        try:
            return env.python(task)
        except Exception:
            # If both attempts fail, return -1
            return "-1"


def improve_all(env, report):
    """Improve the source code for all tasks."""
    source = improve_source(extract(env.doc), report)
    for task in report["results"]:
        if not task["correct"]:
            continue
        source = improve_source(extract(source), report)
    return source


def main():
    # Run the trial to get the report
    report = env.trial(extract(env.doc))
    # Improve the source code for all tasks
    source = improve_all(env, report)
    print(source)


if __name__ == "__main__":
    main()
