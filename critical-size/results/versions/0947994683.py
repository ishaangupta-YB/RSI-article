
"""Version 3. Enhanced reasoning, robust Python execution, and improved output parsing."""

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
    Answer one task using a multi-layered strategy:
    1. Python Code Generation: Primary for math, logic, transformations, and data.
    2. Small Model Reasoning: Fallback for linguistic/riddle tasks.
    3. Robust Parsing: Cleaning and validating the results.
    """

    def get_code(prompt):
        res = env.small(prompt, temperature=0.0)
        if "```python" in res:
            return res.split("```python")[1].split("```")[0].strip()
        return res.strip()

    # --- Strategy 1: Python Code Generation ---
    # We instruct the model to be extremely precise about output formats.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script MUST print ONLY the final answer to stdout. "
        "Guidelines:\n"
        "- If the answer is a fraction, print it as 'a/b'.\n"
        "- If the answer is a decimal, print it as is (e.g., 0.375).\n"
        "- If the answer is a hex value, include the prefix (e.g., 0x4f70).\n"
        "- If the answer is a list/sequence, follow the requested format (e.g., 'a, b, c').\n"
        "- Use only the standard library.\n"
        "Return only the code block starting with ```python"
    )

    code = get_code(code_prompt)

    for attempt in range(4):  # Increased attempts for code correction
        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Clean common artifacts like "The answer is: 42" -> "42"
                    # We only take the last line or the part after a colon to be safe
                    lines = stdout.splitlines()
                    last_line = lines[-1]
                    if ":" in last_line:
                        # Try to extract the part after the last colon
                        potential_ans = last_line.split(":")[-1].strip()
                        # If the split part looks like a valid answer (not empty), use it
                        if potential_ans:
                            return potential_ans
                    return last_line
            
            error_msg = res["stderr"] if res["stderr"] else "No output produced."
            code_prompt = (
                f"Original Task: {task}\n"
                f"Current Code:\n{code}\n"
                f"Error/Issue: {error_msg}\n\n"
                "Rewrite the Python code to fix this error. "
                "Crucially, ensure the script prints ONLY the final answer. "
                "Return only the code block starting with ```python"
            )
            code = get_code(code_prompt)
        except Exception:
            break

    # --- Strategy 2: Direct Reasoning (Fallback) ---
    # If code fails, use CoT. We ask for a specific delimiter to make parsing easier.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Step 1: Analyze the task carefully.\n"
        "Step 2: Perform step-by-step reasoning.\n"
        "Step 3: Determine the final answer.\n\n"
        "Provide your final answer clearly on a new line starting with 'RESULT: '. "
        "The result must be exactly the answer requested (e.g., a number, a word, or a phrase)."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "RESULT:" in reasoning_reply:
        ans = reasoning_reply.split("RESULT:")[-1].strip()
        # Clean trailing punctuation for single-word/number answers
        if len(ans.split()) <= 2:
            ans = ans.rstrip('.')
        return ans

    # --- Strategy 3: Final Hail Mary (Strict Output) ---
    # Minimalist prompt to avoid conversational filler.
    return env.small(f"Task: {task}\nAnswer with the exact result only.", temperature=0.0).strip()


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
        "Observations from failures:\n"
        "- Formatting issues: The model outputted 'a/b' when it should have been a list, or '20336' instead of hex '0x4f70'.\n"
        "- Logic/Math: Some probability and arithmetic tasks failed.\n"
        "- Parsing: The 'RESULT:' extraction or the Python stdout cleaning might be too aggressive or not aggressive enough.\n"
        "- Specificity: Some tasks (like Caesar ciphers or base conversion) are best handled by Python code, but the code generation failed to produce valid solutions or correct formats.\n\n"
        "Refine the code generation prompt to be more explicit about formats (hex, fractions, lists). "
        "Refine the Python output parsing to handle 'The answer is X' more robustly. "
        "Ensure the reasoning fallback is a strong second option. "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
