
"""Version 2: Robust solve() using a self-correcting Python execution loop."""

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
    Answer one task using a multi-step verification loop.
    1. Generate a Python script via env.small.
    2. Execute script via env.python.
    3. If it fails or looks wrong, refine the script and retry.
    4. Fallback to direct small model if code execution is impossible.
    """

    def get_code_prompt(task, error_msg=None, previous_code=None):
        if error_msg:
            return (
                f"The previous Python code failed with error: {error_msg}\n"
                f"Previous code:\n{previous_code}\n\n"
                f"Task: {task}\n"
                "Please fix the code. Output ONLY the corrected Python code. "
                "The script must print the final answer to stdout."
            )
        return (
            f"Task: {task}\n\n"
            "Write a Python script to solve this task. "
            "The script must print ONLY the final answer to stdout. "
            "Do not include explanations, markdown, or extra text. "
            "Ensure it handles math, logic, and edge cases correctly. "
            "Output ONLY the code."
        )

    current_code = None
    last_error = None
    
    # Attempt up to 3 iterations of code generation and execution
    for attempt in range(3):
        prompt = get_code_prompt(task, last_error, current_code)
        code_attempt = env.small(prompt, temperature=0.0)
        
        # Clean code attempt
        if "```python" in code_attempt:
            code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
        elif "```" in code_attempt:
            code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
        code_attempt = code_attempt.strip()
        current_code = code_attempt

        try:
            result = env.python(code_attempt)
            if result["stderr"].strip():
                last_error = result["stderr"]
                continue
            
            stdout = result["stdout"].strip()
            if stdout:
                # If we got a result, we return it. 
                # In a real agent, we might verify it, but here we rely on the code's correctness.
                return stdout
            else:
                last_error = "No output produced by the script."
        except Exception as e:
            last_error = str(e)

    # Final Fallback: Direct small model call if code fails
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide only the final answer. No explanation, no extra text."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "ANALYSIS:\n"
        "1. The current 'solve' function relies on a single attempt at code generation.\n"
        "2. Many failures (like Caesar cipher, math, or logic) occur because the code generated was slightly wrong or didn't handle the specific format.\n"
        "3. Improvements: Implement a retry loop in 'solve' where the error message from 'env.python' is fed back to 'env.small' to fix the code.\n"
        "4. Ensure the script is robust to different output requirements (hex, fractions, etc.).\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
