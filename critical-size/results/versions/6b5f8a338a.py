
"""Version 1. Improved solve() to use Python for reasoning and logic-heavy tasks."""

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
    """Answer one task. Use a Chain-of-Thought approach with Python to solve complex problems."""
    
    # Strategy: Use the small model to generate a Python script that solves the task.
    # This is more robust for math, logic, and string manipulation than direct answering.
    
    prompt = (
        "You are a helpful assistant. Solve the following task by writing a Python script. "
        "The script should print the final answer to stdout. "
        "Use only the standard library. "
        "The task is: " + task + "\n\n"
        "Write only the Python code, no explanation, inside a code block."
    )
    
    # Attempt 1: Direct generation of a Python script
    response = env.small(prompt, temperature=0.0)
    
    # Try to extract code from the small model's response (it might include markdown)
    code = ""
    if "```python" in response:
        code = response.split("```python")[1].split("```")[0].strip()
    elif "```" in response:
        code = response.split("```")[1].split("```")[0].strip()
    else:
        code = response.strip()

    try:
        # Test the generated code
        result = env.python(code)
        if result["stderr"] == "":
            ans = result["stdout"].strip().split('\n')[0]
            if ans:
                return ans
    except Exception:
        pass

    # Attempt 2: If code fails, try a fallback: ask the small model for the answer directly
    # but encourage it to think step by step (CoT)
    fallback_prompt = (
        "Solve this task step by step. Then, provide the final answer in the very last line "
        "starting with 'ANSWER: '. \n\nTask: " + task
    )
    response = env.small(fallback_prompt, temperature=0.0)
    if "ANSWER:" in response:
        return response.split("ANSWER:")[-1].strip()
    
    # Final fallback: just the small model's raw response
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
        + "\n\nImprove the 'solve' function. Current strategy is to use Python to solve tasks. "
        "Think about how to make the code extraction more robust, or how to better use the small model "
        "to generate valid Python code for math and logic. "
        "The small model is bad at math but good at writing code. "
        "The small model is bad at spelling but decent at logic. "
        "The small model is limited to 3 calls per task. "
        "Ensure the code handles cases where the small model provides markdown or extra text.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
