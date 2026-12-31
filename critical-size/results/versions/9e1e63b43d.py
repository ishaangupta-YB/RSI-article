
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
    # Use the small model to generate an initial answer
    initial_answer = env.small(task + "\n\nReply with only the final answer.")
    
    # Try to improve the answer by running code if needed
    try:
        # Attempt to parse the initial answer as a Python expression
        result = eval(initial_answer, {"__builtins__": None}, {})
        return str(result)
    except:
        pass
    
    # If the initial answer is incorrect, try to run code to get the correct answer
    code = f"""
def solve_task():
    return {initial_answer}
    
solve_task()
"""
    result = env.python(code)
    if result["stdout"]:
        return result["stdout"].strip()
    else:
        return initial_answer


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Use the big model to generate an improved version of the file
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    improved_source = extract(env.big(prompt))
    
    # Use the trial function to test the improved version on practice tasks
    trial_report = env.trial(improved_source)
    
    # If the trial report is better, return the improved version
    if trial_report["score"] > report["score"]:
        return improved_source
    
    # Otherwise, return the original source
    return source
