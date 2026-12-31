
"""Version 2. Improved solve() using a robust retry-loop, self-correction, and smarter task classification."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for cases where the model doesn't use the fence correctly
        if "def solve" in reply and "def improve" in reply:
            import re
            match = re.search(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
            if match: return match.group(1)
        raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]


def solve(task, env):
    """
    Answer one task using a structured approach:
    1. Attempt to solve via Python code (best for math/logic/strings).
    2. If code fails, attempt to fix the code using the error message.
    3. If code still fails, fallback to a direct small-model reasoning attempt.
    """

    def try_python_approach(task_description, error_msg=None):
        """Attempts to write and run a script. Returns (success, answer)."""
        if error_msg:
            prompt = (
                f"The previous Python script failed with error: {error_msg}\n"
                f"Task: {task_description}\n"
                f"Please fix the code and provide the corrected version. "
                f"Ensure it prints ONLY the final answer.\n"
                f"Reply with ONLY the Python code inside a {FENCE}python block."
            )
        else:
            prompt = (
                f"Solve this task by writing a Python script that prints the final answer. "
                f"The script must be self-contained, use only the standard library, and print ONLY the final result. "
                f"Task: {task_description}\n\n"
                f"Reply with ONLY the Python code inside a {FENCE}python block."
            )

        response = env.small(prompt)
        try:
            code = extract(response)
            result = env.python(code)
            if result["stderr"] == "":
                # Clean the output: strip whitespace and common artifacts
                ans = result["stdout"].strip()
                if ans:
                    return True, ans
            else:
                return False, result["stderr"]
        except Exception as e:
            return False, str(e)
        return False, "No output"

    # --- Step 1 & 2: Python Code Generation and Correction ---
    # We have 3 small calls and 6 python calls. We'll use up to 2 small calls for code.
    success, result = try_python_approach(task)
    if success:
        return result
    
    # Try one correction step
    success, result = try_python_approach(task, error_msg=result)
    if success:
        return result

    # --- Step 3: Direct Small Model Reasoning ---
    # If code fails, the task might be better suited for direct text reasoning or the small model failed to code it.
    # We use our last small model call for a very specific prompt.
    fallback_prompt = (
        f"Task: {task}\n"
        f"Instructions: Solve the task carefully. If it is a math problem, calculate it step by step. "
        f"If it is a string/list manipulation, be extremely precise with casing and order. "
        f"Provide ONLY the final answer, nothing else."
    )
    return env.small(fallback_prompt).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += f"- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n"
        "The agent's `solve` function uses `env.small` (weak, 3 calls max) and `env.python` (6 runs max).\n\n"
        "Current Issues observed in the report:\n"
        "- Logic errors (e.g., counting sisters incorrectly).\n"
        "- String/Formatting errors (e.g., casing or list order).\n"
        "- Math errors (e.g., probability calculation).\n\n"
        "Your goal: Improve the `solve` function to be more resilient. "
        "Consider:\n"
        "1. Improving the Python code generation prompt (be more explicit about 'print ONLY the answer').\n"
        "2. Implementing a more robust error-correction loop (using the stderr from `env.python`).\n"
        "3. Improving the fallback reasoning prompt.\n"
        "4. Handling edge cases in string parsing (stripping extra quotes/whitespace).\n\n"
        + env.doc
        + "\n\nCURRENT SOURCE:\n" + source
        + "\n\nREPORT:\n" + str(report)
        + "\n\nERROR ANALYSIS:\n" + error_analysis
        + "\n\nReturn the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the new version
    new_source = env.big(prompt)
    return extract(new_source)
