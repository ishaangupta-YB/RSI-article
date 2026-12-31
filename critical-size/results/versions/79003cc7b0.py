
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
    # Step 1: Use small model to generate a first attempt
    first_attempt = env.small(task + "\n\nReply with only the final answer.")
    
    # Step 2: Use small model to refine the answer
    refined_attempt = env.small(
        f"Task: {task}\n\nFirst attempt: {first_attempt}\n\nRefine the answer to be more accurate.\n\nReply with only the final answer."
    )
    
    # Step 3: Use Python to verify the answer with calculations
    try:
        # Try to evaluate the answer as a number if it's a math problem
        if "How much" in task or "What is the probability" in task or "How many" in task:
            answer = eval(refined_attempt)
            return str(answer)
        else:
            return refined_attempt
    except:
        # If evaluation fails, return the refined attempt
        return refined_attempt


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
