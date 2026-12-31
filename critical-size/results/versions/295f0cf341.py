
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
    
    # Check if the small model succeeded
    if small_reply.strip() == "":
        # If the small model failed, try the big model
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
    
    # If the small model succeeded and it's not a math problem, try to use the Python model
    python_code = "import re\nimport math\nprint(" + small_reply.strip() + ")"
    python_reply = env.python(python_code, stdin="")
    if python_reply["stdout"].strip() != "":
        return python_reply["stdout"].strip()
    
    # If all models failed, return the small model's answer
    return small_reply.strip()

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
    
    # Try to use the big model to get a better version
    big_reply = env.big(prompt)
    new_source = extract(big_reply)
    
    # If the big model failed, try to use the Python model to get a better version
    if "def solve" not in new_source or "def improve" not in new_source:
        python_code = "import re\nimport math\n" + source + "\nprint(solve(" + source + ", env))"
        python_reply = env.python(python_code, stdin="")
        if python_reply["stdout"].strip() != "":
            new_source = extract(python_reply["stdout"])
    
    # Return the new source code
    return new_source
