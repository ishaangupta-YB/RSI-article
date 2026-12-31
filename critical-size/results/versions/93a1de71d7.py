
"""Version 3. Enhanced reasoning, robust Python execution, and smarter fallback."""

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
    Solve tasks using a multi-stage approach:
    1. Python-first: Attempt to write a script for math, logic, or transformations.
    2. Python-retry: If code fails, refine the code based on error logs.
    3. Reasoning: If code is unsuitable, use CoT reasoning with the small model.
    4. Cleaning: Aggressively clean the final answer to match expected formats.
    """

    def get_code(prompt):
        res = env.small(prompt, temperature=0.0)
        if "```python" in res:
            return res.split("```python")[1].split("```")[0].strip()
        return res.strip()

    def clean_answer(ans):
        """Clean common model artifacts from the output string."""
        ans = ans.strip()
        # Remove common prefixes
        prefixes = ["Final Answer:", "The answer is", "Answer:", "Result:", "The result is"]
        for p in prefixes:
            if ans.lower().startswith(p.lower()):
                ans = ans[len(p):].strip()
        
        # Remove trailing punctuation if it's not part of a fraction/hex/float
        if len(ans) > 1:
            if ans[-1] in ".,!?" and not (ans[-1].isdigit() or ans[-1] in "x/"):
                ans = ans[:-1].strip()
        return ans

    # --- Strategy 1: Python Code Generation (Primary) ---
    # We explicitly tell the model to handle fractions, hex, and precise math.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Requirements:\n"
        "- Print ONLY the final answer to stdout.\n"
        "- For fractions, use 'a/b' format.\n"
        "- For hex, use '0x...' format.\n"
        "- For probabilities, use decimal or fraction as requested.\n"
        "- For string manipulations, perform them precisely.\n"
        "- Use only the standard library.\n"
        "Return only the code block starting with ```python"
    )

    code = get_code(code_prompt)

    for attempt in range(3):
        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # If the output looks like a multi-line list or something messy,
                    # we try to take the first non-empty line.
                    lines = [l.strip() for l in stdout.split('\n') if l.strip()]
                    if lines:
                        return clean_answer(lines[0])
            
            error_msg = res["stderr"] if res["stderr"] else "No output produced."
            code_prompt = (
                f"Original Task: {task}\n"
                f"Current Code:\n{code}\n"
                f"Error/Issue: {error_msg}\n\n"
                "Rewrite the Python code to fix this error. "
                "Ensure it prints ONLY the final result on one line. "
                "Return only the code block starting with ```python"
            )
            code = get_code(code_prompt)
        except Exception:
            break

    # --- Strategy 2: Reasoning (Fallback) ---
    # If code fails, use Chain of Thought.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. "
        "Be extremely careful with spelling, math, and logic. "
        "After your reasoning, write 'Final Answer: <answer>' where <answer> is the exact result."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "Final Answer:" in reasoning_reply:
        ans = reasoning_reply.split("Final Answer:")[-1].strip()
        return clean_answer(ans)

    # --- Strategy 3: Direct (Hail Mary) ---
    return clean_answer(env.small(f"Task: {task}\nAnswer only with the final result.", temperature=0.0))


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
        "Key improvements needed:\n"
        "1. Robustness in extracting answers (handling multi-line output, extra text, or 'Final Answer:' prefixes).\n"
        "2. Better Python generation for math (fractions, hex, probability) and string tasks (reversing, ciphers).\n"
        "3. A more aggressive cleaning mechanism for the final output string.\n"
        "4. Ensure that the code-execution loop is resilient to common model errors.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
