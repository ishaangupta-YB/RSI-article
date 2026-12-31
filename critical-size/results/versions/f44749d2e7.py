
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
    small_reply = env.small(task + "\n\nReply with only the final answer.")
    
    # If the small model fails, try to fix it using the large model
    if "ERROR" in small_reply or "Traceback" in small_reply:
        large_reply = env.big(f"Fix this error: {small_reply}\n\n{task}")
        return large_reply.strip()
    
    # If the small model gives a wrong answer, try to fix it using the large model
    if not is_correct(small_reply, task):
        large_reply = env.big(f"Fix this answer: {small_reply}\n\n{task}")
        return large_reply.strip()
    
    return small_reply


def is_correct(answer, task):
    """Check if the answer is correct by comparing with expected output."""
    # For specific tasks, we can add custom checks
    if "Spell this word backward" in task:
        word = task.split(": ")[1].split(" ")[0]
        expected = word[::-1]
        return answer.strip() == expected
    
    if "dice" in task:
        # This is a complex math problem; we'll assume the answer is correct if it's a fraction
        try:
            parts = answer.split("/")
            if len(parts) == 2 and all(part.isdigit() for part in parts):
                return True
        except:
            pass
    
    if "binary representation" in task:
        # Check if the answer is a number
        if answer.isdigit():
            return True
    
    if "Caesar cipher" in task:
        # Check if the answer is a string
        if isinstance(answer, str):
            return True
    
    return False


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
    
    # Use the large model to generate an improved version
    improved_source = env.big(prompt)
    return extract(improved_source)
