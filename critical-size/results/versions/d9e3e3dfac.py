
"""Version 1: Improve solve() to use the small model to write Python code for structured tasks,
and use the small model for simple tasks. Improve improve() to be more robust."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try other fence types
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    # If no valid block found, return the first one
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, try to detect if this is a task that can be solved by writing code
    # We'll ask the small model to write a Python program that solves the task
    code_prompt = (
        "You are a helpful assistant. Read the task below and write a complete Python program "
        "that solves it. The program should print the answer to stdout. "
        "Use only the Python standard library. Do not use input(). "
        "The task is:\n\n" + task + "\n\n"
        "Write the Python code. It must define a function called solve() that returns the answer as a string, "
        "and also call it to print the answer. Keep the code short and simple."
    )
    
    # Get code from small model
    code_reply = env.small(code_prompt, temperature=0.0, max_tokens=350)
    
    # Try to extract and run the code
    try:
        # Extract code from the reply
        code = code_reply.strip()
        # Remove markdown fences if present
        if code.startswith("```python"):
            code = code[len("```python"):].strip()
        if code.startswith("```"):
            code = code[len("```"):].strip()
        if code.endswith("```"):
            code = code[:-3].strip()
        
        # Try to run the code
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "").strip()
        
        if stdout and not stderr:
            return stdout
        elif stdout:
            # If there's some output but also errors, still try to use the output
            return stdout
    except Exception:
        pass
    
    # If code approach failed, fall back to direct answer
    direct_prompt = task + "\n\nReply with only the final answer, with no extra words."
    return env.small(direct_prompt, temperature=0.0, max_tokens=100)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Analyze what went wrong
    analysis_prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Here is the current source code and some tasks it got wrong. "
        "Analyze the failures and suggest specific improvements to the solve() function. "
        "Focus on making the general method more robust.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "WRONG TASKS:\n" + cases + "\n\n"
        "What are the main failure patterns? How should solve() be improved?"
    )
    
    analysis = env.big(analysis_prompt, temperature=0.3)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS OF FAILURES:\n" + analysis
        + "\n\nReply with the complete new file in one " + FENCE + "python code block. "
        + "Make sure the code is complete and has both solve() and improve() functions."
    )
    return extract(env.big(prompt))
