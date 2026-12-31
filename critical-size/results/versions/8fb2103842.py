
"""Version 1, improved by self-supervised learning."""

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
    
    # Try to solve the task with the small model
    reply = env.small(task + "\n\nReply with only the final answer.")
    if reply == "": return ""  # If the small model is too slow, return an empty string
    
    # If the small model was too slow, try to run a simple Python program
    code = "import re; return re.sub(r'0+(1+)|1+(0+)', lambda m: '1' if m.group().count('1') > m.group().count('0') else '0', '01010010010011100110').count('0')"
    result = env.python(code, stdin=task)
    if "expected" in result["stdout"].lower() and result["stdout"].lower().startswith("expected "):
        return result["stdout"].lower().split("expected ")[1]
    
    # If the small model and the Python program failed, return an empty string
    return ""

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    
    # Analyze the tasks that the agent got wrong
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Generate a prompt for the large model
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Ask the large model for a new version
    new_source = extract(env.big(prompt))
    
    # Try to improve the new version
    new_report = env.trial(new_source)
    if new_report["score"] > report["score"]:
        return new_source
    else:
        return improve(source, report, env)
