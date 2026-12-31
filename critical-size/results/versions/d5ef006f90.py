
"""Version 1. Improved solve() to use a Python interpreter for reasoning and verification."""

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
    """Answer one task. Uses a multi-step approach: reasoning via Python or small model."""
    
    # Strategy 1: Attempt to solve via Python code generation. 
    # This is powerful for math, logic, and string manipulation.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script should print the final answer. "
        "Use only the standard library. Ensure the answer is printed as the exact string required."
    )
    
    code_reply = env.small(python_prompt, temperature=0.0)
    
    try:
        # Try to extract and run code
        code = extract(code_reply)
        # We wrap the code to ensure it prints the result and handles potential errors
        result = env.python(code)
        if result["stderr"] == "" and result["stdout"].strip():
            return result["stdout"].strip().split('\n')[0]
    except Exception:
        pass

    # Strategy 2: If Python fails or code is nonsensical, use the small model directly
    # with a prompt that encourages step-by-step thought (Chain of Thought).
    cot_prompt = (
        f"Task: {task}\n\n"
        "Think step by step. First, analyze the problem. "
        "Then, calculate or process the result carefully. "
        "Finally, provide the answer in the format: 'Final Answer: <answer>'"
    )
    cot_reply = env.small(cot_prompt, temperature=0.0)
    
    if "Final Answer:" in cot_reply:
        return cot_reply.split("Final Answer:")[-1].strip()
    
    # Fallback: Just return the small model's best guess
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
        + "\n\nImprove the logic in solve(). Current version uses Python code generation and CoT. "
        "Consider how to make the code extraction more robust or how to handle different task types (math vs logic vs string)."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
