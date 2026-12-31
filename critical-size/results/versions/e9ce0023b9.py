
"""Version 1, written by an improved agent."""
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
    # Try small model first
    try:
        return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=350)
    except Exception:
        # If small model fails, try again with a different prompt
        try:
            return env.small(task + "\n\nTry to write a Python program to solve this problem.", temperature=0.0, max_tokens=350)
        except Exception:
            # If small model still fails, try to write a Python program to solve the problem
            try:
                code = env.small(task + "\n\nWrite a Python program to solve this problem.", temperature=0.0, max_tokens=400)
                return env.python(code, stdin=task)
            except Exception:
                # If all else fails, just return the prompt
                return task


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
    # Try to write a more general solution using the large model
    new_source = extract(env.big(prompt))
    # Try to run the new solution on a few practice tasks
    report2 = env.trial(new_source)
    # If the new solution is better, return it
    if report2["score"] > report["score"]:
        return new_source
    # Otherwise, try to combine the current solution with the new solution
    else:
        current_code = extract(env.python(source, stdin=""))
        new_code = extract(env.python(new_source, stdin=""))
        combined_code = current_code + "\n\n" + new_code
        return extract(env.python(combined_code, stdin=""))
