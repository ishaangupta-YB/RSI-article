
"""Version 1. Improved solve() to use a Python interpreter for reasoning and calculation."""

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
    """Answer one task using a small model to generate a Python script to solve it."""
    # Strategy: Use the small model to write a Python script that computes the answer.
    # This overcomes its weakness in arithmetic and logic.
    
    prompt = (
        "You are an expert Python programmer. Solve the following task by writing a Python script. "
        "The script should print only the final answer as its stdout.\n\n"
        "TASK: " + task + "\n\n"
        "Write a script that calculates the answer. Use standard library only. "
        "Ensure the final result is printed via print()."
    )
    
    # Attempt 1: Generate code
    code_resp = env.small(prompt, temperature=0.0)
    
    # Try to extract code from the small model's response
    import re
    code_match = re.search(r"```python\n(.*?)\n```", code_resp, re.DOTALL)
    if not code_match:
        # Fallback: try to find any block or just use the whole thing if it looks like code
        code = code_resp.replace("```python", "").replace("```", "").strip()
    else:
        code = code_match.group(1)

    # Execute the code
    for _ in range(3):
        res = env.python(code)
        if res["stderr"] == "":
            stdout = res["stdout"].strip()
            if stdout:
                # Clean up common prefixes if the small model is chatty
                # (though we asked for only the answer)
                return stdout.split('\n')[-1].strip()
        
        # If it failed, ask the small model to fix it
        prompt = (
            "The following Python code failed to solve the task.\n"
            "TASK: " + task + "\n"
            "CODE:\n" + code + "\n"
            "ERROR:\n" + res["stderr"] + "\n"
            "Please provide a corrected version of the code in a ```python block."
        )
        code_resp = env.small(prompt, temperature=0.0)
        code_match = re.search(r"```python\n(.*?)\n```", code_resp, re.DOTALL)
        if code_match:
            code = code_match.group(1)
        else:
            code = code_resp.replace("```python", "").replace("```", "").strip()

    # If code execution fails completely, fallback to a direct answer attempt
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
