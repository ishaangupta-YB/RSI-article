
"""Version 1. Improved solve() using Python code generation to handle logic, math, and counting tasks."""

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
    """
    Answer one task. Use the small model to write a Python script that solves the task,
    then execute it to get a reliable answer.
    """
    # Strategy: Ask the small model to write a Python script that calculates the answer.
    # We instruct it to print ONLY the final result.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should print only the final answer as a single string or number. "
        "Do not include any explanations or extra text in the output. "
        "Use only the standard library."
    )
    
    # Attempt 1: Direct code generation
    response = env.small(prompt, temperature=0.0)
    
    # Try to extract code from the response (it might be in a block or just raw)
    code = ""
    if FENCE + "python" in response:
        code = extract(response)
    else:
        # If no fence, try to see if the whole response is valid python
        code = response.strip()

    # Try to execute the code
    try:
        # We wrap it to catch potential errors and ensure we get the stdout
        result = env.python(code)
        if result["stderr"] and not result["stdout"].strip():
            # If stderr exists but stdout is empty, the code might have failed
            # Try a fallback: ask the small model to just give the answer directly
            return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)
        
        if result["stdout"].strip():
            return result["stdout"].strip()
    except Exception:
        pass

    # Fallback 2: If code execution fails, try asking for the answer directly
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function to be more robust. Current strategy uses Python execution. "
        "Consider how to handle cases where the small model fails to write valid code or produces incorrect logic. "
        "Maybe try multiple attempts or a different prompting strategy for the code generation. "
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
