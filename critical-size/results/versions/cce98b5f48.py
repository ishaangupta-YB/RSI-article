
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
    # Use the small model for initial attempt
    initial_attempt = env.small(task + "\n\nReply with only the final answer.")
    
    # If initial attempt fails, try to fix it with the big model
    if not initial_attempt.strip() or "ERROR" in initial_attempt:
        fixed_attempt = env.small(
            f"Fix this task: {task}\n"
            f"Initial attempt: {initial_attempt}\n"
            f"Reply with only the final answer."
        )
        return fixed_attempt
    return initial_attempt


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Use the big model to generate an improved version
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate an improved version
    improved_source = extract(env.big(prompt))
    
    # Run trial to evaluate the improved version
    trial_report = env.trial(improved_source)
    
    # If the trial report is better, return the improved version
    if trial_report["score"] > report["score"]:
        return improved_source
    
    # Otherwise, return the current source
    return source
