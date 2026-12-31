
"""Version 3. Enhanced Python-first approach with robust error correction and multi-strategy fallback."""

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
    Improved solve strategy:
    1. Heavy emphasis on Python for math, logic, counting, and string manipulation.
    2. Uses a self-correction loop for Python errors.
    3. Fallback to CoT reasoning for linguistic/nuance tasks.
    4. Final fallback to a direct answer extraction.
    """

    def get_code(prompt):
        res = env.small(prompt, temperature=0.0)
        if "```python" in res:
            return res.split("```python")[1].split("```")[0].strip()
        return res.strip()

    # --- Strategy 1: Python Code Generation (Primary) ---
    # We detect if the task looks like it needs math/logic/counting/string manipulation.
    # We use a very strict prompt to force the model to be a programmer.
    
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. "
        "The script MUST: \n"
        "1. Perform all calculations, logic, or string transformations.\n"
        "2. Print ONLY the final result to stdout (no extra text, no 'The answer is').\n"
        "3. If the answer is a fraction, print it as 'a/b'.\n"
        "4. If the answer is a decimal, print it clearly.\n"
        "5. If the task involves counting or logic, use explicit loops or conditions.\n"
        "6. Use only the standard library.\n"
        "Return ONLY the code block starting with ```python"
    )

    code = get_code(code_prompt)

    for attempt in range(4):  # Increased attempts for code correction
        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Clean common model artifacts like trailing dots or extra spaces
                    # but keep fractions/decimals intact.
                    if len(stdout.split()) == 1:
                        return stdout.rstrip('.')
                    return stdout
            
            # Error correction
            error_msg = res["stderr"] if res["stderr"] else "No output produced (check if you printed anything)."
            code_prompt = (
                f"Original Task: {task}\n"
                f"Current Code:\n{code}\n"
                f"Error/Issue: {error_msg}\n\n"
                "Rewrite the Python code to fix this error. "
                "Ensure it prints ONLY the final answer to stdout. "
                "Return ONLY the code block starting with ```python"
            )
            code = get_code(code_prompt)
        except Exception as e:
            error_msg = str(e)
            code_prompt = f"Fix this error in the code: {error_msg}\nCode:\n{code}\nReturn only ```python code block."
            code = get_code(code_prompt)

    # --- Strategy 2: Chain of Thought Reasoning (Fallback) ---
    # If Python fails, we use CoT to let the small model "think" it through.
    
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Step-by-step reasoning:\n"
        "1. Analyze the input and identify the core question.\n"
        "2. Work through the logic or math carefully.\n"
        "3. Double-check the final result against the constraints.\n\n"
        "Provide your final answer at the very end on a new line, "
        "preceded by 'Final Answer: '."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "Final Answer:" in reasoning_reply:
        ans = reasoning_reply.split("Final Answer:")[-1].strip()
        # Clean up trailing punctuation for single-word/number answers
        if len(ans.split()) <= 2: # Allow for 'a/b' or '0.5'
            ans = ans.rstrip('.')
        return ans

    # --- Strategy 3: Direct Extraction (Hail Mary) ---
    # Just ask for the answer directly.
    return env.small(f"Task: {task}\nAnswer with only the final result.", temperature=0.0).strip().rstrip('.')


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the 'solve' function. \n"
        "Key Lessons from Failures:\n"
        "- Math/Probability: The model often fails to use Python for complex probability (dice) or growth (parasites). Force Python for any math.\n"
        "- Logic/Counting: 'How many legs' or 'How many sisters' are logic/counting tasks. Python is much better at these than reasoning.\n"
        "- String Manipulation: Caesar ciphers and reversing lists should be handled via Python code to avoid character errors.\n"
        "- Output Cleaning: The model sometimes adds extra spaces or punctuation (e.g., 'agree , answered' instead of 'agree, answered'). Python's .join() is safer.\n"
        "- Binary/Base Conversion: Use Python's int(s, base) or custom logic in a script.\n\n"
        "Ensure the Python approach is extremely robust and the error-correction loop is aggressive. "
        "If a task mentions numbers, math, logic, counting, or 'reversing/decrypting', prioritize the Python path."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
