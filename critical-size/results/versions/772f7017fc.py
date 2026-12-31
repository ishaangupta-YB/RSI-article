
"""Version 2. Improved solve() with a robust retry loop, error feedback, and specialized handling for math and strings."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for different markdown styles
        if "```python" in reply:
            parts = [reply.split("```python")[1].split("```")[0]]
        else:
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
    Answer one task using a prioritized loop:
    1. Try to write a Python script to solve the task.
    2. If Python fails (error or wrong output), use the error to refine the script.
    3. If Python is clearly not working, use a multi-step Chain of Thought with the small model.
    """

    # --- STRATEGY 1: PYTHON-CENTRIC ---
    # We attempt to solve via code first, as it handles math and logic best.
    code_prompt = (
        f"Write a Python script to solve this task. The script must print ONLY the final answer to stdout. "
        f"Task: {task}\n"
        "Ensure the script handles edge cases and performs calculations precisely. "
        "Output only the code, no explanation."
    )
    
    code_attempt = env.small(code_prompt)
    if "```python" in code_attempt:
        code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        code_attempt = code_attempt.split("```")[1].split("```")[0].strip()

    # We have up to 6 runs for Python. We'll use a loop to allow for self-correction.
    for attempt in range(3):
        try:
            res = env.python(code_attempt)
            stdout = res["stdout"].strip()
            stderr = res["stderr"].strip()

            if stderr:
                # Refine code based on stderr
                refine_prompt = (
                    f"The following Python code failed with error: {stderr}\n"
                    f"Code:\n{code_attempt}\n"
                    "Fix the code and provide the complete corrected version. "
                    "Output only the code."
                )
                code_attempt = env.small(refine_prompt)
                if "```python" in code_attempt:
                    code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
                elif "```" in code_attempt:
                    code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
                continue

            if stdout:
                # Check if stdout looks like a reasonable answer. 
                # If it's very long or contains multiple lines, it might be wrong.
                # But for now, we return it.
                return stdout
        except Exception:
            pass

    # --- STRATEGY 2: REASONING-CENTRIC ---
    # If code fails, use CoT. We try a more structured prompt.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Step 1: Analyze the task carefully. If it's math, write out the steps. "
        "If it's a cipher or string task, perform the transformation step-by-step. "
        "If it's logic, identify the entities and their relationships.\n"
        "Step 2: Perform the final computation or transformation.\n"
        "Step 3: State the final answer clearly. "
        "The final answer must be the very last thing in your response, "
        "preceded by 'Final Answer: '."
    )
    
    cot_reply = env.small(cot_prompt)
    if "Final Answer:" in cot_reply:
        return cot_reply.split("Final Answer:")[-1].strip()

    # Final fallback: extreme simplification
    return env.small(f"Solve this task and provide only the answer: {task}")


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    for r in wrong:
        error_analysis += (
            f"TASK: {r['task']}\n"
            f"EXPECTED: {r['expected']}\n"
            f"GOT: {r['got']}\n"
            f"ERROR: {r.get('error', 'N/A')}\n\n"
        )

    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n"
        "The agent's `solve` function failed on several tasks. Analyze the failures and improve the code.\n\n"
        "COMMON FAILURE MODES OBSERVED:\n"
        "1. Caesar Ciphers/String manipulation: The model might guess wrong or use incorrect shifts.\n"
        "2. Math: Floating point issues or logic errors in the generated Python script.\n"
        "3. Logic/Counting: Miscounting entities or relationships.\n"
        "4. Formatting: Returning extra text when only the answer was needed.\n\n"
        "IMPROVEMENT STRATEGIES:\n"
        "- For Python: Improve the way we prompt for code. Ensure the agent knows to handle string manipulation or brute-force searches if needed.\n"
        "- For Reasoning: Improve the Chain of Thought prompt to be more rigorous.\n"
        "- For Errors: Implement a loop where `env.small` can see the `stderr` of its own code and fix it.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "REPORT:\n" + str(report) + "\n\n"
        "FAILED TASKS ANALYSIS:\n" + error_analysis + "\n\n"
        "Return the complete improved source code in one ```python block."
    )
    
    return extract(env.big(prompt))
