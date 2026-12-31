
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
    # Use the small model to generate a Python program that solves the task.
    # This approach allows us to handle a wide variety of tasks by generating code.
    prompt = f"Write a Python program that solves the following task:\n{task}\n\nReturn only the answer as a string.\n"
    code = env.small(prompt, temperature=0.0, max_tokens=350)
    # Execute the generated code in a safe environment to get the result.
    result = env.python(code, stdin="")
    # Extract the answer from the result.
    try:
        answer = eval(result["stdout"].strip())
    except Exception:
        answer = result["stdout"].strip()
    return str(answer)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    # Analyze the wrong results to understand what needs improvement.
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
