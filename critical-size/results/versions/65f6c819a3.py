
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
    # Try to solve the task using the small model
    small_answer = env.small(task + "\n\nReply with only the final answer.")
    if small_answer.strip() != "":
        return small_answer.strip()
    
    # If the small model failed, try to generate a Python program to solve it
    code = env.small(
        f"""You are given a task: {task}
        You must write a Python program that solves this task. Return only the code.
        Use only the standard library. Do not print anything. Just return the code.
        The code should be enclosed in triple backticks as a Python code block."""
    )
    
    # Extract the code from the response
    code_block = code.strip().split("```")[1].strip()
    if code_block:
        try:
            # Run the code and capture the output
            result = env.python(code_block)
            return result["stdout"].strip()
        except Exception as e:
            # If there's an error, return the error message
            return str(e)
    
    # If all else fails, return the original answer
    return small_answer


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Use the large model to generate an improved version
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the large model to generate an improved version
    improved_source = env.big(prompt)
    return extract(improved_source)
