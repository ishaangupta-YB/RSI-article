
"""Version 1. Improved solve() with a Python-based verification loop and improved improve() with meta-reasoning."""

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
    Answer tasks by attempting to write a Python script to solve them.
    Uses the small model to generate code, then executes it to get the answer.
    """
    # Strategy: Ask the small model to write a Python script that calculates the answer.
    # This overcomes weaknesses in mental arithmetic, spelling, and logic.
    
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script should print the final answer to stdout and nothing else. "
        "Ensure the logic is robust. \n\n"
        "TASK: " + task + "\n\n"
        "Python script:"
    )
    
    # Attempt 1: Generate and run code
    for _ in range(3):
        try:
            response = env.small(prompt, temperature=0.0)
            # Try to extract code from the small model's response
            # The small model might wrap code in backticks or just provide it
            code = response
            if "```python" in response:
                code = response.split("```python")[1].split("```")[0]
            elif "```" in response:
                code = response.split("```")[1].split("```")[0]
            
            # Clean up common artifacts
            code = code.strip()
            
            result = env.python(code)
            if result["stderr"] == "":
                stdout = result["stdout"].strip()
                if stdout:
                    return stdout
            
            # If failed, refine the prompt slightly for the next attempt
            prompt = "Your previous code failed or produced no output. Please fix it and provide only the Python code.\n\n" + prompt
        except Exception:
            continue

    # Fallback: If code generation fails, try a direct answer
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """
    Analyze failures and rewrite the agent to be more robust.
    """
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent consists of a `solve` function (used for tasks) and an `improve` function (used to rewrite itself).\n\n"
        "GOAL: Improve the `solve` function so it handles a wider variety of tasks (math, logic, counting, coding) "
        "more reliably using its available tools (env.small and env.python).\n\n"
        "RULES:\n"
        "- `solve` has at most 3 calls to `env.small` and 6 calls to `env.python`.\n"
        "- `solve` must return a string.\n"
        "- The small model is bad at math/spelling but okay at Python. Use `env.python` to verify logic.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + (cases if cases else "No failures reported.") + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "INSTRUCTIONS:\n"
        "1. Analyze why the current `solve` failed (e.g., did it try to answer directly instead of using code?).\n"
        "2. Improve the code-generation loop in `solve`. Ensure it handles extracting code from the small model's output.\n"
        "3. Improve the `improve` function to be more analytical.\n"
        "4. Return the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
