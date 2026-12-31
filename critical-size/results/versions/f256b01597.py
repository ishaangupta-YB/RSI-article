
"""Version 1: Improved solve() via Python-based verification and reasoning."""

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
    1. Attempt to write a Python script to solve the task (ideal for math/logic).
    2. If that fails or is unsuitable, use the small model to reason.
    3. Always try to verify the answer with the small model or a script.
    """
    
    # Strategy 1: Try to solve via Python if it looks like a math/logic/coding problem
    # We ask the small model to generate a python script to solve the task.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script that calculates the answer. "
        "The script must print the final answer as the very last line of output. "
        "Use only the standard library. Do not include any other text in the output."
    )
    
    # We use a loop to try and get a working script
    for _ in range(2):
        script_reply = env.small(python_prompt, temperature=0.0)
        # Clean the reply to get just the code
        code = script_reply.replace("```python", "").replace("```", "").strip()
        try:
            # Check if it's valid code and runs
            res = env.python(code)
            if res["stderr"] == "" and res["stdout"].strip():
                ans = res["stdout"].strip().split('\n')[-1].strip()
                # Verify the answer with the small model to be sure
                verify_prompt = f"The answer to '{task}' is '{ans}'. Is this correct? Reply with 'Yes' or 'No'."
                if "yes" in env.small(verify_prompt, temperature=0.0).lower():
                    return ans
        except Exception:
            continue

    # Strategy 2: Reasoning/Direct Answer
    # If Python fails, use the small model to reason and then extract the answer.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Think step by step. First, show your reasoning. "
        "Then, provide the final answer on a new line starting with 'ANSWER: '"
    )
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "ANSWER:" in reasoning_reply:
        return reasoning_reply.split("ANSWER:")[-1].strip().split('\n')[0].strip()
    
    # Fallback: Simple direct prompt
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
        + "\n\nImprove the solve() function to be more robust. Current solve() attempts to use Python scripts for calculation and reasoning for others. "
        "Consider how to better detect if a task needs code, how to handle formatting, or how to use the 3-call limit more effectively.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
