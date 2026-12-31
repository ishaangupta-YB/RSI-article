
"""Version 1: Improved solve() using a Code Interpreter pattern to handle math and logic tasks."""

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
    Answer one task. Uses a multi-step approach:
    1. Try to generate a Python script to solve the problem via env.small.
    2. Execute the script via env.python.
    3. If execution fails or output is wrong, try a direct small model call as fallback.
    """
    
    # Strategy: Attempt to write a script that solves the task.
    # We instruct the small model to output ONLY the python code.
    prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script should print only the final answer to stdout. "
        "Do not include explanations, only the code.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON CODE:"
    )
    
    code_attempt = env.small(prompt, temperature=0.0)
    
    # Clean code attempt (remove markdown if small model included it)
    if "```python" in code_attempt:
        code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
    code_attempt = code_attempt.strip()

    # Try to execute the code
    try:
        # We limit attempts to avoid infinite loops or excessive usage
        result = env.python(code_attempt)
        if result["stderr"] == "" and result["stdout"].strip():
            ans = result["stdout"].strip()
            # Basic validation: if the small model's code output is nonsense, we might need fallback
            if len(ans) < 100: # Reasonable answer length
                return ans
    except Exception:
        pass

    # Fallback: If code execution fails, ask the small model for the answer directly
    # This covers cases where the task is a simple question or the code generation failed.
    fallback_prompt = task + "\n\nReply with only the final answer."
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Construct a more detailed prompt for the big model to analyze failures
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Your goal is to improve the 'solve' function to handle a wider variety of tasks, "
        "especially math, logic, base conversions, and probability, by using the 'env.python' tool effectively.\n\n"
        "RULES:\n"
        "- env.small: weak, unreliable at math, good at short Python.\n"
        "- env.python: runs Python code. Use this for math/logic!\n"
        "- env.big: your current intelligence (used only in improve).\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "Improve the solve() function to be more robust. A better approach is to use the small model "
        "to generate a Python script that solves the task, then run that script using env.python(). "
        "Handle cases where the code generation might fail by falling back to a direct small model call. "
        "Ensure the code handles edge cases like hex formatting or large numbers.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
