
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
    # Try the small model first
    try:
        return env.small(task + "\n\nReply with only the final answer.", max_tokens=200)
    except (SyntaxError, ValueError):
        pass
    
    # If the small model fails, try the small model with a hint
    try:
        return env.small(task + "\n\nHint: Use a loop or recursion.\n\nReply with only the final answer.", max_tokens=200)
    except (SyntaxError, ValueError):
        pass
    
    # If the small model still fails, try the big model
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
    # Try the big model first
    try:
        new_source = extract(env.big(prompt))
        # If the big model suggests a new solve() function, try it
        try:
            new_report = env.trial(new_source)
            new_score = new_report["score"]
            if new_score > report["score"]:
                return new_source
        except (SyntaxError, ValueError):
            pass
    except (SyntaxError, ValueError):
        pass
    
    # If the big model fails, try a simple improvement
    new_source = source.replace("env.small", "env.small(max_tokens=200)")
    return new_source
