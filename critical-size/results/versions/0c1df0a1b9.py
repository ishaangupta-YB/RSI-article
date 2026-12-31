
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
    # Attempt 1: Use the small model to generate a solution
    attempt1 = env.small(task + "\n\nReply with only the final answer.")

    # Attempt 2: If the first attempt fails, try to generate a solution by breaking down the task
    if "Error" in attempt1 or attempt1.strip() == "":
        parts = task.split("\n")
        subtasks = [env.small(f"Solve this part of the task: {p}\n\nReply with only the final answer.") for p in parts]
        attempt2 = "\n".join(subtasks)

        if "Error" in attempt2 or attempt2.strip() == "":
            # Attempt 3: If both previous attempts fail, use the small model to generate a plan
            plan = env.small(f"Plan how to solve this task: {task}\n\nReply with a step-by-step plan.")
            attempt3 = env.small(f"Follow this plan to solve the task: {plan}\n\nReply with only the final answer.")
        else:
            return attempt2
    else:
        return attempt1

    return attempt3

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] + "\nERROR: " + r["error"] if "error" in r else "" for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the mistakes and suggest improvements. Consider using multiple attempts or different strategies in solve().\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
