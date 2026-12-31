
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
    # Handle math problems using the small model for basic calculations
    if "probability" in task or "dice" in task or "coin flips" in task or "convert base" in task:
        # Use the small model for basic calculations
        try:
            # Try to calculate the answer directly
            answer = env.small(task + "\n\nReply with only the final answer.")
            return answer.strip()
        except:
            pass
    
    # For decryption tasks, use the small model to generate the answer
    if "Caesar cipher" in task:
        try:
            answer = env.small(task + "\n\nReply with only the final answer.")
            return answer.strip()
        except:
            pass
    
    # For all other tasks, use the small model to generate the answer
    try:
        answer = env.small(task + "\n\nReply with only the final answer.")
        return answer.strip()
    except:
        pass
    
    # If all else fails, return an empty string
    return ""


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
