
"""Version 1. Improved solve() using a Python-based reasoning loop to handle math and logic tasks."""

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
    """Answer one task. Use a Python-based scratchpad approach to improve accuracy."""
    
    # Strategy 1: Try to write a Python script to solve it if it looks like math/logic
    # We ask the small model to generate a script or a step-by-step thought process.
    # Since we have 3 calls, we use the first to generate a plan/code.
    
    prompt = (
        "Solve this task. If it involves math, probability, or complex logic, "
        "write a Python script to find the exact answer. "
        "If it is a text task, provide the answer. "
        "Return your response in this format:\n"
        "THOUGHT: <your reasoning>\n"
        "CODE: ```python\n<optional code>\n```\n"
        "ANSWER: <the final answer>\n\n"
        "TASK: " + task
    )
    
    response = env.small(prompt, temperature=0.0)
    
    # Check if code was provided
    if "```python" in response:
        try:
            code_part = response.split("```python")[1].split("```")[0].strip()
            # We wrap the code to extract the answer if the user's code prints it
            # or we just run it and see if it prints the answer.
            # To make it robust, we'll look for the ANSWER: tag in the response.
            res = env.python(code_part)
            if res["stderr"] == "":
                # If the code printed something, that might be the answer.
                # But the prompt asks for ANSWER: tag.
                pass 
        except:
            pass

    # If the response contains an ANSWER tag, use it.
    if "ANSWER:" in response:
        return response.split("ANSWER:")[1].strip().strip('`').strip()

    # Fallback: If no clear answer, try one more direct attempt or return the raw response
    # cleaned up.
    return response.strip()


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
        + "\n\nImprove the solve() function. Currently, it's too simple. It should use the env.python tool more effectively to verify math, logic, or complex reasoning. It should attempt to write and run code to solve tasks. "
        "Make the reasoning loop more robust. Ensure it can handle different formats of responses from the small model.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
