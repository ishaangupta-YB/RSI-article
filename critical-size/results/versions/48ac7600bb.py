
"""Version 1. Improved solve() using a Chain-of-Thought and Python verification loop."""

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
    Answer one task using a multi-step approach:
    1. Use the small model to generate a Python script to solve the problem.
    2. Execute the script using env.python.
    3. If it fails or produces nothing, try to reason directly.
    """
    
    # Strategy 1: Try to solve via Python code (best for math, logic, and counting)
    code_prompt = (
        f"Write a Python script to solve this task. "
        f"The script should print the final answer as its only output. "
        f"Task: {task}\n\n"
        "Provide only the code inside a ```python block."
    )
    
    code_reply = env.small(code_prompt)
    
    # Attempt to extract and run code
    try:
        # Simple extraction for the small model's likely output
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].strip()
        else:
            code = code_reply.strip()
            
        result = env.python(code)
        if result["stderr"] == "" and result["stdout"].strip():
            ans = result["stdout"].strip().split('\n')[0]
            # Basic validation: if it's a number/word, it's likely correct
            return ans
    except Exception:
        pass

    # Strategy 2: Chain of Thought reasoning via the small model
    # If code fails, we ask for a step-by-step reasoning process.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Let's think step by step. First, analyze the question. "
        "Second, perform any necessary calculations or logical deductions. "
        "Third, provide the final answer clearly at the end. "
        "Format the final answer as: 'Final Answer: <answer>'"
    )
    
    cot_reply = env.small(cot_prompt)
    if "Final Answer:" in cot_reply:
        return cot_reply.split("Final Answer:")[-1].strip().strip('\"').strip("'")
    
    # Strategy 3: Fallback to direct answer
    return env.small(task + "\n\nReply with only the final answer.")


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
        + "\n\nImprove the solve() function. Current issues: It fails on logic/math (needs Python) and reasoning (needs CoT). "
        "Ensure the Python extraction is robust and the fallback reasoning is strong. "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
