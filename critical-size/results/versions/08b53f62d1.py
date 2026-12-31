
"""Version 1. Improved solve() with a Python-based reasoning loop and improved improve()."""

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
    Answer one task. Uses a Python-based reasoning loop to overcome the 
    limitations of the small model (arithmetic, logic, programming).
    """
    # Step 1: Try to generate a Python script to solve the problem.
    # We ask the small model to write a script that prints the final answer.
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script should perform the necessary calculations or logic and "
        "print only the final answer as its stdout. "
        "Do not include any other text or explanations in the output.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON SCRIPT:"
    )
    
    response = env.small(prompt, temperature=0.0)
    
    # Attempt to extract and run the code
    # The small model might not use the FENCE, so we try a simple cleanup
    code = response
    if "```python" in response:
        code = response.split("```python")[1].split("```")[0].strip()
    elif "```" in response:
        code = response.split("```")[1].strip()
    
    # Clean up common conversational filler if it didn't use fences
    if "import" not in code and "def" not in code and "print" not in code:
        # If it's just a raw script, we try to run it directly
        pass

    try:
        # Try running the code directly
        res = env.python(code)
        if res["stderr"] == "":
            ans = res["stdout"].strip()
            if ans:
                return ans
    except Exception:
        pass

    # Step 2: Fallback/Refinement. If the script failed or produced nothing, 
    # ask the small model to try again, specifically focusing on the logic.
    prompt_retry = (
        "The previous attempt to solve this via Python failed or was incorrect. "
        "Let's try again. Think step by step. "
        "Write a Python script that solves this task precisely. "
        "The script must print ONLY the final answer.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON SCRIPT:"
    )
    response = env.small(prompt_retry, temperature=0.0)
    code = response
    if "```python" in response:
        code = response.split("```python")[1].split("```")[0].strip()
    elif "```" in response:
        code = response.split("```")[1].strip()

    try:
        res = env.python(code)
        if res["stderr"] == "":
            ans = res["stdout"].strip()
            if ans:
                return ans
    except Exception:
        pass

    # Step 3: Final fallback. If all else fails, ask for just the answer.
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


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
        + "\n\nImprove the solve() function. It currently uses a Python-based approach. "
        "Consider making the code extraction more robust, or adding a 'reflection' step "
        "where it checks if the Python output makes sense, or trying different prompt strategies. "
        "The small model is weak at math but okay at Python. Use that to your advantage.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
