
"""Version 1. Improved solve() using a Python-based verification loop and improved improve() logic."""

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
    1. Attempt to solve directly with the small model.
    2. If the task looks like it requires computation, math, or logic, 
       write and run a Python script to find the answer.
    """
    
    # Strategy 1: Try to generate a Python script to solve the problem.
    # This is robust for math, bitwise, and string manipulation.
    prompt_code = (
        f"Solve this task by writing a Python script that prints the final answer. "
        f"The script should be self-contained and use only the standard library. "
        f"The final answer must be printed via print().\n\n"
        f"TASK: {task}\n\n"
        f"Reply with ONLY the Python code inside a {FENCE}python block."
    )
    
    try:
        code_reply = env.small(prompt_code)
        code = extract(code_reply)
        
        # Attempt to run the code
        result = env.python(code)
        if result["stderr"] == "":
            ans = result["stdout"].strip()
            if ans:
                return ans
    except Exception:
        pass

    # Strategy 2: If code generation fails or runs incorrectly, fallback to direct small model answer.
    # We ask the small model to be more careful.
    fallback_prompt = (
        f"Solve this task. Think step by step. "
        f"If it involves math, calculate carefully. If it involves strings, process them precisely.\n\n"
        f"TASK: {task}\n\n"
        f"Reply with only the final answer."
    )
    return env.small(fallback_prompt).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Analyze errors to provide better context to the big model
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += f"- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Your goal is to improve the `solve` function so it gets more tasks right on the first try. "
        "The `solve` function is constrained to 3 calls to `env.small` and 6 calls to `env.python` per task.\n\n"
        "Current Strategy: The current version tries to write a Python script to solve the task. "
        "If that fails, it falls back to a direct answer.\n\n"
        "Improvement Ideas:\n"
        "- Better prompt engineering for the code generation.\n"
        "- Better handling of different task types (math vs text).\n"
        "- Improved error handling/retries within the 3-call limit.\n"
        "- Using the Python environment to verify the small model's output if possible.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n" + error_analysis
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the new version
    return extract(env.big(prompt))
