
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
    # Try to solve the task using the small model
    small_answer = env.small(task + "\n\nReply with only the final answer.")
    
    # If the small model's answer is wrong, try to fix it using the big model
    if small_answer.strip() != "":  # Check if the answer is non-empty
        # Use the big model to refine the answer
        big_answer = env.big("You are a math problem solver. Please check if the following answer is correct: " + small_answer + "\n\nIf it's incorrect, provide the correct answer.")
        big_answer = big_answer.strip()
        if big_answer != small_answer:
            return big_answer
    
    # If the answer is still incorrect, try to compute it directly
    try:
        # Try to evaluate the answer as a Python expression
        result = eval(small_answer)
        return str(result)
    except:
        pass
    
    # If all else fails, return the small model's answer
    return small_answer


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Use the big model to generate a better version of the file
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improved code
    improved_source = env.big(prompt)
    improved_source = extract(improved_source)
    
    # Return the improved source code
    return improved_source
