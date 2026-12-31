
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

def run_code(code, stdin=""):
    """Run a piece of Python code and return its output."""
    return env.python(code, stdin)["stdout"].strip()

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Use the small model to generate initial code
    code = env.small(task + "\n\nReply with a Python code snippet that solves the task.")

    # Run the generated code and return the output
    try:
        output = run_code(code)
        return output
    except Exception as e:
        # If an error occurs, use the small model to generate a correction
        error_task = f"Fix this Python code to work: {code}\n\nError: {e}"
        corrected_code = env.small(error_task)
        try:
            output = run_code(corrected_code)
            return output
        except Exception as e:
            return f"Error: {e}"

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
