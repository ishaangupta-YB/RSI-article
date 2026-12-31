
"""Version 1: improved solve() to use small model for reasoning + Python verification where possible."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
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
    # First, ask the small model to write a Python program that solves the task
    prompt = (
        "You are a helpful assistant. Write a Python program that solves the following task. "
        "The program should print only the final answer (a number or short string), nothing else. "
        "Use only standard library. Be careful with arithmetic and logic.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write a Python script that computes and prints the answer."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract Python code from the reply
    code = None
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) >= 2:
            code = parts[1].split(FENCE)[0].strip()
    elif "```" in reply:
        parts = reply.split("```")
        if len(parts) >= 2:
            code = parts[1].strip()
            if code.startswith("python"):
                code = code[6:].strip()
    
    if code:
        # Try running the code
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
        except Exception:
            pass
    
    # Fallback: ask the small model directly for the answer
    reply2 = env.small(
        task + "\n\nReply with only the final answer, as a single number or word. No explanation.",
        temperature=0.0,
        max_tokens=50
    )
    return reply2.strip()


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
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey insights for improving solve():\n"
        "1. The small model is bad at arithmetic and reasoning. Always have it write a Python program that does the computation.\n"
        "2. For word problems (family relations, animal legs, etc.), the Python program should encode the logic explicitly.\n"
        "3. Make the prompt to the small model very explicit about what the Python program should do.\n"
        "4. If the first attempt fails, try a different prompt or approach.\n"
        "5. Consider using env.python to verify answers or do calculations directly.\n"
        "6. For binary string problems, the Python program should implement the algorithm correctly.\n"
        "7. For counting problems (legs, etc.), have the program define a dictionary of counts and compute the sum.\n"
        "8. For relationship problems, have the program reason through the family tree.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
