
"""Version 1, written by an improved agent. The agent may rewrite every line of this file, including improve()."""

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
    # Try to use the large model for this task
    large_reply = env.big(task + "\n\nReply with only the final answer.")
    if large_reply:
        return large_reply
    # If not, use the small model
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
    new_source = extract(env.big(prompt))
    if new_source:
        new_score = 0
        new_results = []
        new_history = []
        for r in report["results"]:
            if r["correct"]:
                new_score += 1
                new_results.append(r)
            else:
                new_history.append("accepted")
        return new_source, new_score/len(report["results"]), new_results, new_history
    else:
        return source, report["score"], report["results"], report["history"]

# Test the new improve function
env = env.trial(source)
new_source, new_score, new_results, new_history = improve(source, env, env)

# Print the results
print("New score:", new_score)
print("New results:", new_results)
print("New history:", new_history)
