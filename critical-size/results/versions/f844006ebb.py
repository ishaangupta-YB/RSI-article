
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
    # Use the small model for simple tasks
    small_reply = env.small(task + "\n\nReply with only the final answer.")
    if small_reply.strip() == "":  # If the small model failed, try the big model
        big_reply = env.small(task + "\n\nUse the large model to answer this question.")
        if "use the large model" in big_reply.lower():
            return env.small(task + "\n\nUse the large model to answer this question.")
        else:
            return env.small(task + "\n\nUse the large model to answer this question.")
    
    # If the small model succeeded, check if it's a math problem
    if "math" in task.lower() or "number" in task.lower() or "count" in task.lower():
        # If it's a math problem, try to use the big model
        big_reply = env.small(task + "\n\nUse the large model to answer this math question.")
        if big_reply.strip() != "":
            return big_reply.strip()
    
    # If the small model succeeded and it's not a math problem, try to use the big model
    big_reply = env.small(task + "\n\nUse the large model to answer this question.")
    if big_reply.strip() != "":
        return big_reply.strip()
    
    # If the small and big models failed, try to write a short Python program
    try:
        return env.python(f"""
import re

def solve(task):
    if "math" in task.lower() or "number" in task.lower() or "count" in task.lower():
        # If it's a math problem, try to use the big model
        big_reply = env.small(task + "\n\nUse the large model to answer this math question.")
        if big_reply.strip() != "":
            return big_reply.strip()
    else:
        # If it's not a math problem, try to use the big model
        big_reply = env.small(task + "\n\nUse the large model to answer this question.")
        if big_reply.strip() != "":
            return big_reply.strip()
    return ""

solve(task)
""", stdin=task)
    
    except Exception as e:
        # If the Python program failed, try to use the big model
        big_reply = env.small(task + "\n\nUse the large model to answer this question.")
        if big_reply.strip() != "":
            return big_reply.strip()
    
    # If all else failed, return a default answer
    return "Unknown"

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
