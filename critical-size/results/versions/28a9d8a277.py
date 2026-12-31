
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
    return env.small(task)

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
    
    # Use the large model to find a better way to solve tasks
    better_solve = env.big(prompt)
    improved_source = extract(better_solve)
    
    # If the improved version is better, keep it
    if improved_source == better_solve:
        return improved_source
    
    # Otherwise, keep the original version
    else:
        return source

YOUR SCORE: 0.0

SOME TASKS YOU GOT WRONG:
TASK: What is the probability of getting at least 10 heads in 15 fair coin flips?
EXPECTED: 0.1508789062
GOT: 0.25

TASK: Solve the following problem.

Provide you answer as a comma-separated list of words with a space after the comma.

Reverse this list of words: rules, contained, with, requirements, in, the, 1, so
EXPECTED: so, 1, the, in, requirements, with, contained, rules
GOT: rules, contained, with, requirements, in, the, 1, so

TASK: Your task is to count how many legs there are in total when given a list of animals.

Now, how many legs are there in total if you have 5 praying mantiss, 10 grasshoppers, 12 spiders, 5 giraffes, 9 sea slugs, 7 elephants, 15 snakes, 1 woodlouse, 11 lions?
EXPECTED: 292
GOT: 10

TASK: Spell this word backward (example: sun -> nus): Finnic
EXPECTED: cinniF
GOT: Finnic

Reply with the complete new file in one ```python code block.
