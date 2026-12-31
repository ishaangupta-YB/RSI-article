
"""Version 1. Improved solve() using a Python-based verification loop to handle reasoning and arithmetic tasks."""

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
    Answer one task. 
    Uses a multi-step approach: 
    1. Ask the small model to write a Python script to solve the problem.
    2. Execute the script.
    3. If execution fails or output is nonsensical, try to fix it.
    4. If the script is likely to work, return its output.
    """
    
    # Strategy: Most difficult tasks (math, base conversion, counting) are best solved by writing code.
    # We ask the small model to provide a Python script that prints ONLY the final answer.
    
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script must print ONLY the final answer to stdout, with no extra text or explanations.\n\n"
        "TASK: " + task + "\n\n"
        "Provide your solution in a single code block starting with ```python."
    )
    
    # Attempt 1: Generate and run code
    response = env.small(prompt)
    
    try:
        # Try to extract code from the small model's response
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0].strip()
        else:
            code = response.strip()
            
        # Run the code
        result = env.python(code)
        if not result["stderr"] and result["stdout"].strip():
            # Return the cleaned stdout
            return result["stdout"].strip().split('\n')[0]
    except Exception:
        pass

    # Attempt 2: If code fails, fallback to asking the model for just the answer directly
    # This handles cases where the model is better at direct answering than coding.
    fallback_prompt = task + "\n\nReply with only the final answer. No units, no text."
    response = env.small(fallback_prompt)
    return response.strip()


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
    return extract(env.big(prompt))
