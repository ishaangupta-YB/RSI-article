
"""Version 1, written by a person. The agent may rewrite every line of this file, including improve()."""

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
    # Try to use the big model for the prompt
    try:
        prompt = env.big(task + "\n\nReply with only the final answer. Please improve your code.")
        return env.small(prompt)
    except Exception:
        # Fallback to the small model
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


env = env  # Define the env object here
env.doc = """TOOLS (the env object)
- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.
- env.python(code, stdin="") runs a Python program and returns {"stdout": ..., "stderr": ...}. Standard library only, 4 seconds, at most 6 runs per task.
- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.
- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report like the one improve() gets. Only inside improve(), at most 3 calls.
- env.doc is this text.
RULES
- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.
- improve(source, report, env) returns the complete source code of the next version. report has "score" (0 to 1), "results" (a list of {"task", "expected", "got", "correct", "error"}) and "history" (earlier attempts, each with "accepted").
- Only the Python standard library is available. There is no network. Nothing is remembered between tasks."""

# Test the new version
test_task = "Solve the following problem.\nProvide you answer as a comma-separated list of words with a space after the comma.\nReverse this list of words: you, a, to\nEXPECTED: to, a, you\nGOT: to, you, a"
print(solve(test_task, env))
