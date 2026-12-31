
"""Version 1. Improved solve() using a Python-based reasoning loop to handle arithmetic and logic."""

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
    """Answer one task. Uses a Python interpreter to verify logic and perform calculations."""
    
    # Step 1: Ask the small model to generate a Python script to solve the problem.
    # We instruct it to be robust and handle the specific constraints.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script that calculates the answer to this task. "
        "The script should print the final answer as the only output. "
        "If the answer is a fraction, print it as 'numerator/denominator'. "
        "If it's hex, print it as '0x...'. "
        "Ensure you use standard libraries only. "
        "Focus on accuracy for math, counting, or logic."
    )
    
    response = env.small(prompt, temperature=0.0)
    
    # Try to extract code from the small model's response
    import re
    code_match = re.search(r"```python\s*(.*?)\s*```", response, re.DOTALL)
    if not code_match:
        # Fallback: try to find anything that looks like code
        code_match = re.search(r"(def\s+.*|import\s+.*|print\(.*\))", response, re.DOTALL)
    
    code = code_match.group(1) if code_match else response

    # Step 2: Execute the code
    try:
        result = env.python(code)
        if result["stderr"]:
            # If it failed, try a second attempt with a more guided prompt
            retry_prompt = f"The previous code failed with error: {result['stderr']}\nTask: {task}\nWrite a corrected Python script."
            response = env.small(retry_prompt, temperature=0.0)
            code_match = re.search(r"```python\s*(.*?)\s*```", response, re.DOTALL)
            code = code_match.group(1) if code_match else response
            result = env.python(code)
            
        if result["stdout"].strip():
            return result["stdout"].strip()
    except Exception:
        pass

    # Step 3: Final fallback - if code fails, ask the small model for just the answer
    return env.small(f"Task: {task}\nReply with only the final answer.", temperature=0.0).strip()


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
        + "\n\nImprove the solve() method to be more robust. Current version uses Python execution to solve tasks. "
        "If the small model fails to write good code, consider improving the prompt or the way code is extracted/handled. "
        "Perhaps implement a multi-step reasoning loop (Plan -> Code -> Verify) within solve()."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
