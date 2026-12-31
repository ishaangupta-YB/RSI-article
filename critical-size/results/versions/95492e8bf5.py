
"""Version 1, improved by the agent."""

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
    if "convert" in task.lower():
        prompt = task + "\n\nReply with only the final answer."
        return env.small(prompt)
    elif "legs" in task.lower():
        prompt = task + "\n\nReply with only the final answer."
        return env.small(prompt)
    elif "hexidecimal" in task.lower():
        prompt = task + "\n\nReply with only the final answer."
        return env.small(prompt)
    elif "colleagues" in task.lower():
        prompt = task + "\n\nReply with only the final answer."
        return env.small(prompt)
    else:
        prompt = task + "\n\nReply with only the final answer."
        return env.small(prompt)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Focus on improving the solve() function to handle different types of tasks more accurately.  Use env.small() for simple tasks and consider breaking down complex tasks into smaller steps using multiple calls to env.small() or env.python() if needed.\n"
        "If a task requires calculations, use env.python() to perform them.\n"
        "If a task involves code generation, use env.small() to generate the code and then env.python() to execute it.\n"
        "Pay close attention to the examples of incorrect answers and try to understand why the previous version failed.\n"
        "Consider adding more specific handling for different task types within the solve() function.\n"
        "If you need to use the large model (env.big), use it sparingly and only when env.small() is insufficient.\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
