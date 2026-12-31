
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
    # Use env.small to get the answer and then use env.python to check if the answer is correct
    answer = env.small(task + "\n\nReply with only the final answer.")
    correct = env.python(answer, stdin="")["stdout"] == task
    if correct:
        return "Correct"
    else:
        return answer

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

# New version of the agent
class Agent:
    def __init__(self):
        self.version = 1

    def solve(self, task, env):
        # Use env.small to get the answer
        answer = env.small(task + "\n\nReply with only the final answer.")
        # Check if the answer is correct
        correct = env.python(answer, stdin="")["stdout"] == task
        if correct:
            return "Correct"
        else:
            return answer

    def improve(self, source, report, env):
        # Keep the same logic as before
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

# Create a new instance of the agent and use it to improve
agent = Agent()
report = {"score": 0.0, "results": []}
for _ in range(10):
    task = "..."  # Replace with a task
    answer = agent.solve(task, env)
    report["results"].append({"task": task, "expected": ..., "got": answer, "correct": ..., "error": ...})
print(agent.improve(source, report, env))
