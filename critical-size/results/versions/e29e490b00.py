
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
    
    # If the answer is incorrect, use the big model to refine it
    if not initial_answer or initial_answer.strip() == "":
        refined_answer = env.big(task + "\n\nReply with only the final answer.")
        return refined_answer.strip()
    
    # Try to evaluate the answer to check for correctness
    try:
        # For arithmetic problems, evaluate the answer as a Python expression
        if "0x" in initial_answer:
            # Handle hexadecimal values
            return str(int(initial_answer, 16))
        elif "0o" in initial_answer:
            # Handle octal values
            return str(int(initial_answer, 8))
        elif "0b" in initial_answer:
            # Handle binary values
            return str(int(initial_answer, 2))
        else:
            # Try to evaluate the answer as a Python expression
            return str(eval(initial_answer))
    except:
        # If evaluation fails, use the big model to refine
        refined_answer = env.big(task + "\n\nReply with only the final answer.")
        return refined_answer.strip()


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
