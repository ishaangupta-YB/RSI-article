
"""Version 3. Enhanced reasoning, robust Python execution, and multi-strategy fallback."""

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
    Solve tasks using a tiered approach:
    1. Python Sandbox: For math, logic, counting, base conversion, and ciphers.
    2. Chain-of-Thought Reasoning: For linguistic/relational tasks.
    3. Direct Extraction: For simple queries.
    """

    def get_code(prompt):
        res = env.small(prompt, temperature=0.0)
        if "```python" in res:
            return res.split("```python")[1].split("```")[0].strip()
        return res.strip()

    # --- Strategy 1: Python Execution (The Heavy Lifter) ---
    # We instruct the model to be extremely careful with math (fractions) and string logic.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer to stdout. "
        "Guidelines:\n"
        "- For probability/fractions: Use `fractions.Fraction` and print as 'a/b'.\n"
        "- For large numbers/hex: Use integer arithmetic and print exactly as requested.\n"
        "- For string tasks: Use standard string methods.\n"
        "- For logic/counting: Explicitly model the entities and iterate.\n"
        "- If the answer is a number, do not include units.\n"
        "Return only the code block starting with ```python"
    )

    code = get_code(code_prompt)

    for attempt in range(4):  # Increased attempts for code
        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Clean common model artifacts like "The answer is: 42"
                    # but prioritize the raw output if it looks like a result.
                    return stdout
            
            error_msg = res["stderr"] if res["stderr"] else "No output produced."
            code_prompt = (
                f"Original Task: {task}\n"
                f"Current Code:\n{code}\n"
                f"Error/Issue: {error_msg}\n\n"
                "Rewrite the Python code to fix this error. Ensure it prints ONLY the final answer. "
                "Return only the code block starting with ```python"
            )
            code = get_code(code_prompt)
        except Exception as e:
            error_msg = str(e)
            code_prompt = f"Error in execution: {error_msg}. Fix the code: {code}"
            code = get_code(code_prompt)

    # --- Strategy 2: Chain-of-Thought Reasoning (Linguistic/Logic Fallback) ---
    # If Python fails (likely due to a task that isn't easily programmable), use CoT.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. "
        "1. Analyze the requirements and constraints. "
        "2. Work through the logic or calculation carefully. "
        "3. State the final answer clearly on a new line starting with 'Final Answer: '."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "Final Answer:" in reasoning_reply:
        ans = reasoning_reply.split("Final Answer:")[-1].strip()
        # Clean trailing period if it's a single word/number
        if len(ans.split()) <= 3: 
            ans = ans.rstrip('.')
        return ans

    # --- Strategy 3: Direct/Strict Prompting (The Last Resort) ---
    # Sometimes the model just needs to be told to stop talking.
    return env.small(f"Task: {task}\nProvide only the final answer, nothing else.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The next version of you will be tested on tasks you have not seen.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILURES:\n" + cases
        + "\n\nImprove the 'solve' function to handle the failures above.\n"
        "Key improvements needed:\n"
        "- Better handling of mathematical precision (use fractions module).\n"
        "- Better handling of hex/bit manipulation.\n"
        "- Better handling of string/cipher tasks.\n"
        "- More robust extraction of the final answer from the small model.\n"
        "- Ensure the Python code is the first and most aggressive strategy.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
