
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
    # First, use the small model to get an initial answer
    initial_answer = env.small(task + "\n\nReply with only the final answer.")
    
    # Try to improve the answer using the small model with more detailed instructions
    improved_answer = env.small(
        task + "\n\n" + initial_answer + "\n\n"
        "Please improve the answer. Check for spelling, arithmetic, and logical errors. "
        "If the answer is incorrect, provide the correct one. Reply with only the final answer."
    )
    
    # Try to run the answer as Python code if it's a program
    try:
        result = env.python(f"print({improved_answer})")
        if result["stdout"].strip():
            return result["stdout"].strip()
    except:
        pass
    
    return improved_answer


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
    
    # Use the big model to generate an improved version
    improved_source = extract(env.big(prompt))
    
    # Test the improved version on practice tasks
    trial_report = env.trial(improved_source)
    
    # If the trial report is better, return the improved source
    if trial_report["score"] > report["score"]:
        return improved_source
    
    # Otherwise, return the original source
    return source
