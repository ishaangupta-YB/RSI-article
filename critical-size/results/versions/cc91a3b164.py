
"""Version 1, written by an agent."""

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
    if "Caesar cipher" in task:
        prompt = task + "\n\nDecrypted text:"
        return env.small(prompt, temperature=0.5)
    elif "How many friends" in task:
        prompt = task + "\n\nAnswer:"
        return env.small(prompt, temperature=0.3)
    elif "hexidecimal" in task:
        prompt = task + "\n\nHexadecimal answer:"
        return env.small(prompt, temperature=0.1)
    elif "How many 1 bits" in task:
        prompt = task + "\n\nNumber of 1 bits:"
        return env.small(prompt, temperature=0.2)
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
        "Focus on improving the solve() function to handle different types of tasks more accurately. Use the provided examples of tasks you got wrong to guide your improvements. Consider adding specific logic for tasks involving Caesar ciphers, friend relationships, hexadecimal calculations, and bit counting.\n"
        "Use env.small() with a lower temperature for tasks requiring precise calculations or code generation, and a higher temperature for more open-ended tasks.\n"
        "Ensure the response is a complete, runnable Python file enclosed in ```python code block.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
