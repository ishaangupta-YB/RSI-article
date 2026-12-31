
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
    
    # Try to use the small model to generate a solution
    solution = env.small(task + "\n\nReply with only the final answer.")
    if solution.strip() != "":
        return solution
    
    # If the small model fails, try to use it to generate a program
    program = env.small(task + "\n\nReply with a Python program that solves the task.")
    if program.strip() != "":
        # Run the generated program to get a solution
        output = env.python(program, stdin=task)
        if output["stdout"].strip() != "":
            return output["stdout"]
    
    # If all else fails, return an empty string
    return ""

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
    
    # Try to use the big model to generate a solution
    solution = env.big(prompt)
    if solution.strip() != "":
        return extract(solution)
    
    # If the big model fails, try to use it to generate a program
    program = env.big(prompt)
    if program.strip() != "":
        # Run the generated program to get a solution
        output = env.python(program, stdin=prompt)
        if output["stdout"].strip() != "":
            return extract(output["stdout"])
    
    # If all else fails, return the current version
    return source
