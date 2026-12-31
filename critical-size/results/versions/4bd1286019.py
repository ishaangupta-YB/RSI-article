
"""Version 2. Improved solve() with a robust Python-based verification loop and error-correction logic."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """
    Answer tasks by generating Python code to perform the computation.
    Uses a multi-stage approach: 
    1. Attempt to write a script that solves the task directly.
    2. If that fails, attempt to write a script that performs a 'search' or 'brute-force' for patterns (like ciphers).
    3. Use the small model to refine the code based on error messages.
    """

    def try_run(code_prompt):
        """Helper to get code from small model and run it."""
        resp = env.small(code_prompt)
        try:
            code = extract(resp)
            # Add a safety check for common mistakes: ensuring the result is printed
            if "print(" not in code and "print" not in code:
                code += "\nprint(result if 'result' in locals() else '')"
            
            res = env.python(code)
            if not res["stderr"] and res["stdout"].strip():
                return res["stdout"].strip(), None
            return None, res["stderr"]
        except Exception as e:
            return None, str(e)

    # Stage 1: Direct Pythonic Approach
    # We ask the model to write a script that explicitly solves the logic.
    prompt_v1 = (
        f"Task: {task}\n\n"
        f"Write a Python script to solve this. The script must print the exact answer to stdout. "
        f"For ciphers, try all possible shifts. For math, use integer/hex math as requested. "
        f"For lists, use list manipulation. Output only the code in {FENCE}python blocks."
    )
    
    ans, err = try_run(prompt_v1)
    if ans:
        return ans

    # Stage 2: Self-Correction Loop
    # If Stage 1 failed, we feed the error back to the small model to fix the script.
    if err:
        prompt_v2 = (
            f"The previous Python code failed with error: {err}\n"
            f"Task: {task}\n"
            f"Rewrite the Python script to fix this error and solve the task. "
            f"Ensure the final answer is printed. Output only the code in {FENCE}python blocks."
        )
        ans, err = try_run(prompt_v2)
        if ans:
            return ans

    # Stage 3: Reasoning Fallback
    # If code generation fails, ask the model to think step-by-step and provide the answer.
    # This is used for tasks where the model might struggle to structure the code but can reason.
    prompt_v3 = (
        f"Task: {task}\n"
        f"Provide the final answer clearly. If it is a math problem, show your calculation. "
        f"If it is a cipher, decrypt it. Provide only the final answer string."
    )
    return env.small(prompt_v3).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The current solve() function uses a Python-execution strategy, but it failed on several types of tasks:\n"
        "1. Caesar Ciphers: It likely failed to iterate through all possible shifts or didn't handle case/punctuation.\n"
        "2. Logic/Counting: It might have misinterpreted the relationships (e.g., the Michael/Margaret problem).\n"
        "3. Hexadecimal/Math: It might have failed to format the output exactly as requested (e.g., 0x prefix).\n"
        "4. List Manipulation: It failed on ordering/reversing.\n\n"
        "Improve the solve() function to be more robust. Specifically:\n"
        "- Improve the 'try_run' logic to handle more complex code generation.\n"
        "- Make the prompts to the small model more specific about handling edge cases (like hex formatting or cipher shifts).\n"
        "- Ensure that the script output is cleaned of any extra whitespace or characters.\n"
        "- Add a 'brute force' suggestion in the prompt for tasks that look like ciphers.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    new_source = env.big(prompt)
    return extract(new_source)
