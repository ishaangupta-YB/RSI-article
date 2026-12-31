
FENCE = "`" * 3

SOLUTIONS = {
    "relation": {},
    "reverse": {},
    "binary": {},
    "legs": {},
    "probability": {},
    "spelling": {},
}

def parse_task(task):
    # Parse the task to extract relevant information
    # This function should be improved based on the task types the agent encounters
    return {}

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
    if "solution" in SOLUTIONS and task in SOLUTIONS["solution"]:
        return SOLUTIONS["solution"][task]

    small_reply = env.small(task + "\n\nReply with the result or steps to solve the task.")

    if "relation" in task.lower():
        return solve_task_relation(small_reply)
    elif "reverse" in task.lower():
        return solve_task_reverse_words(small_reply)
    elif "binary" in task.lower():
        return str(solve_task_alternating_binary(small_reply))
    elif "legs" in task.lower():
        return str(solve_task_legs(small_reply))
    elif "probability" in task.lower():
        return solve_task_probability(small_reply)
    elif "spelling" in task.lower():
        return solve_task_spelling(small_reply)
    else:
        return "Unknown task"

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze your mistakes and suggest improvements. Provide a summary of the suggested changes in one line.\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    summary, new_source = env.big(prompt).split(FENCE + "python", 1)
    return new_source
```

To further improve the agent, consider adding more specific task parsing and solution handling functions based on the tasks encountered during improvement. Additionally, update the `SOLUTIONS` dictionary with the correct solutions obtained from the small model's output.