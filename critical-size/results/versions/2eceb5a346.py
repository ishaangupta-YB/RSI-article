
"""Version 1. Improved solve() to use Python for reasoning and math."""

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
    """Answer one task. Use Python to perform calculations and reasoning."""
    # First, try to ask the small model to write a Python script that solves the task.
    # This is much more reliable for math, bitwise operations, and counting.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should print only the final answer as its standard output. "
        "Do not include any explanations or other text. "
        "Use only the standard library."
    )
    
    # We use the small model to generate the code.
    code_reply = env.small(prompt, temperature=0.0)
    
    # Attempt to clean and run the code
    try:
        # Try to extract code from potential markdown blocks in small model output
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
            
        # Run the code
        result = env.python(code)
        if result["stderr"] == "":
            ans = result["stdout"].strip()
            if ans:
                return ans
    except Exception:
        pass

    # If code execution fails or produces no output, fallback to a direct question
    # to the small model, but ask it to think step-by-step in a scratchpad-like way
    # if possible, though we only get the final answer.
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function. It currently tries to use Python to solve tasks but might fail on parsing or logic. "
        "Consider making the code generation more robust or adding a fallback mechanism. "
        "Ensure that the agent can handle mathematical, logic, and counting tasks by leveraging env.python effectively.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
