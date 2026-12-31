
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
    # Try to use the small model first
    try:
        reply = env.small(task + "\n\nReply with only the final answer.", max_tokens=200)
    except Exception:
        # If the small model fails, use the big model
        reply = env.small(task + "\n\nReply with only the final answer.")
    # If the model still fails, return an error message
    if "error" in reply:
        return "Error: unable to answer task"
    # Extract the answer from the reply
    answer = reply.split("\n\n")[-1].strip()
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
    # Use the big model to generate the new version
    new_version = extract(env.big(prompt))
    # If the new version is the same as the current version, use the trial function to generate a new version
    if new_version == source:
        report = env.trial(new_version)
        new_version = extract(env.big(prompt))
    return new_version
