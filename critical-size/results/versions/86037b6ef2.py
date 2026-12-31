
"""Version 1, improved to use Python for reasoning and verification."""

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
    """Answer one task. Use Python to solve math, logic, or complex string problems."""
    
    # Strategy: Instead of asking the small model for the answer directly,
    # we ask it to write a Python script that calculates the answer.
    # This leverages the small model's ability to write code and the env.python tool's accuracy.
    
    prompt = (
        "You are a helpful assistant. Solve the following task by writing a Python script. "
        "The script should print only the final answer as its standard output. "
        "Do not include any explanations, only the code.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON CODE:"
    )
    
    # Attempt 1: Generate code and run it
    for _ in range(3):
        code_response = env.small(prompt, temperature=0.0)
        try:
            # Clean code block if the small model included it
            clean_code = code_response.replace("```python", "").replace("```", "").strip()
            result = env.python(clean_code)
            if result["stderr"] == "":
                ans = result["stdout"].strip()
                if ans:
                    return ans
        except Exception:
            pass

    # Fallback: If code generation fails, try a direct question as a last resort
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Analyze the failure modes
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nImprove the solve() method. Current strategy is code generation. "
        "Consider error handling, code cleaning, or different prompting strategies to make the Python execution more robust."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
