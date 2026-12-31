
"""
Version 1, rewritten by the agent.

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
    # Use the small model to generate code snippets for the task
    code_snippets = [env.small(f"Write a function to solve this task: {task}\n\nFunction:") for _ in range(3)]
    solutions = []

    for snippet in code_snippets:
        try:
            result = env.python(f"{snippet}\nreturn solution")
            solutions.append(result["stdout"].strip())
        except Exception as e:
            print(f"Error occurred: {e}")

    # If multiple solutions are generated, use the small model to choose the best one
    if len(solutions) > 1:
        best_solution = env.small(f"Which solution is best?\n\nSolution 1: {solutions[0]}\nSolution 2: {solutions[1]}")
        return best_solution.strip()

    # If only one solution is generated or the best solution can't be determined, return the first solution
    return solutions[0]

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
"""
