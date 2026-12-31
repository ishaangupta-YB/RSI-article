
"""Version 1, written by an agent. The agent may rewrite every line of this file, including improve()."""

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
    try:
        return str(eval(task))
    except (NameError, SyntaxError):
        return env.small(task + "\n\nReply with only the final answer.")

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

class Task:
    def __init__(self, task, env):
        self.task = task
        self.env = env

    def solve(self):
        return solve(self.task, self.env)

class Trial:
    def __init__(self, source, report):
        self.source = source
        self.report = report

class Model:
    def __init__(self, env, lifetime_budget):
        self.env = env
        self.lifetime_budget = lifetime_budget
        self.lifetime = lifetime_budget

    def get(self):
        if self.lifetime == 0:
            return self.env.trial(self.source)
        else:
            self.lifetime -= 1
            return self.env.big(self.prompt)

class Agent:
    def __init__(self, source, env):
        self.source = source
        self.env = env
        self.model = Model(env, 10)

    def improve(self, source, report):
        self.source = improve(source, report, self.env)

def main():
    agent = Agent(extract(env.doc), env)
    trial = Trial(agent.source, agent.model.get())
    source = agent.source
    report = trial.report
    agent.improve(source, report)

print(main())
