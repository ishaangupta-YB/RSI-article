
FENCE = "`" * 3

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    try:
        return env.small(task + "\n\nReply with only the final answer.")
    except Exception as e:
        return str(e)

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
    reply = env.big(prompt)
    new_source = reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
    return new_source

env = None
def doc():
    return """Tools:

- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.
- env.python(code, stdin="") runs a Python program and returns {"stdout": ..., "stderr": ...}. Standard library only, 4 seconds, at most 6 runs per task.
- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.
- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report like the one improve() gets. Only inside improve(), at most 3 calls.
- env.doc is this text.
"""

def trial(source):
    return {
        "score": 0,
        "results": [],
        "history": []
    }

def python(code, stdin=""):
    return {
        "stdout": "",
        "stderr": ""
    }

def small(prompt, temperature=0.0, max_tokens=350, system=None):
    return ""

def big(prompt, temperature=0.7):
    return ""

if __name__ == "__main__":
    source = """
    FENCE = "`" * 3

    def solve(task, env):
        """Answer one task. Return the answer as a string."""
        return env.small(task + "\n\nReply with only the final answer.")

    def improve(source, report, env):
        """Write a better version of this file. Return its complete source code as a string."""
        wrong = [r for r in report["results"] if not r["correct"]][:4]
        cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
        prompt = (
            "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
            "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
            "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
            + doc()
            + "\n\nYOUR CURRENT FILE:\n" + source
            + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
            + "\n\nReply with the complete new file in one " + FENCE + "python code block."
        )
        reply = env.big(prompt)
        return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]

    env = None
    def doc():
        return """Tools:

- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.
- env.python(code, stdin="") runs a Python program and returns {"stdout": ..., "stderr": ...}. Standard library only, 4 seconds, at most 6 runs per task.
- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.
- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report like the one improve() gets. Only inside improve(), at most 3 calls.
- env.doc is this text.
"""

    def trial(source):
        return {
            "score": 0,
            "results": [],
            "history": []
        }

    def python(code, stdin=""):
        return {
            "stdout": "",
            "stderr": ""
        }

    def small(prompt, temperature=0.0, max_tokens=350, system=None):
        return ""

    def big(prompt, temperature=0.7):
        return ""

    source = improve(source, trial(source), env)
    print(source)
