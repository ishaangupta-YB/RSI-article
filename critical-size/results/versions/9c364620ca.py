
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
    # Try the small model first for quick responses
    small_reply = env.small(task + "\n\nReply with only the final answer.")
    
    # If the small model fails, try the big model
    if "ERROR" in small_reply:
        big_reply = env.big(task + "\n\nReply with only the final answer.")
        return big_reply.strip()
    
    # Check if the small model's answer is correct
    if small_reply.strip() != "ERROR" and small_reply.strip() != "":
        return small_reply.strip()
    
    # If the small model fails, try the big model
    big_reply = env.big(task + "\n\nReply with only the final answer.")
    return big_reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Analyze the tasks to understand common issues
    task_analysis = ""
    for r in wrong:
        task_analysis += f"TASK: {r['task']}\n"
        task_analysis += f"EXPECTED: {r['expected']}\n"
        task_analysis += f"GOT: {r['got']}\n"
        task_analysis += f"ERROR: {r['error']}\n\n"
    
    # Use the big model to generate a more robust version
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS OF WRONG TASKS:\n" + task_analysis
        + "\n\nPlease improve the solve() function to handle these types of tasks better.\n"
        + "Focus on tasks like base conversion, letter counting, hexadecimal calculations, and Caesar cipher decryption.\n"
        + "Ensure the function uses the small model for quick responses and the big model for complex tasks.\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
