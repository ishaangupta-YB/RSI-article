
"""Version 1. The agent may rewrite every line of this file, including improve()."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without the 'python' tag
        parts = reply.split(FENCE)[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: have the small model write a Python program to solve the task,
    # then run it and return the output.
    
    # First, ask the small model to write a Python script that solves the task
    prompt = (
        "Write a Python program that solves the following task and prints ONLY the final answer.\n"
        "The program should be self-contained (no input needed) and print the answer to stdout.\n"
        "Do not print anything else.\n\n"
        "Task:\n" + task + "\n\n"
        "Python program:"
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract the Python code from the reply
    code = reply.strip()
    
    # Try to extract code block if present
    if "```python" in code:
        parts = code.split("```python")
        if len(parts) >= 2:
            code = parts[1].split("```")[0].strip()
    elif "```" in code:
        parts = code.split("```")
        if len(parts) >= 2:
            code = parts[1].strip()
    
    # If the code starts with something that looks like an answer rather than code,
    # just return it directly
    if code and not any(kw in code for kw in ["print", "def ", "import", "#", "=", "for ", "while "]):
        # Might just be the answer
        return code.strip()
    
    # Run the Python code
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    except Exception:
        pass
    
    # Fallback: ask the small model directly
    direct_prompt = task + "\n\nReply with only the final answer."
    direct_reply = env.small(direct_prompt, temperature=0.0, max_tokens=350)
    return direct_reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        "Key insight: The small model is weak at arithmetic and reasoning but decent at "
        "writing Python code. So solve() should have the small model write a Python "
        "program to compute the answer, then run that program with env.python() and "
        "return the output. This is much more reliable than asking the small model to "
        "compute directly.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
