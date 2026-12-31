
"""Version 2. Improved reasoning, code generation, and fallback mechanisms."""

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
    Answer one task using a hierarchical approach:
    1. Attempt to write a Python script (best for math, logic, and data processing).
    2. If Python fails, attempt a direct 'reasoning' prompt to the small model.
    3. Use a 'Chain of Thought' style prompt for the small model to improve accuracy.
    """

    def get_code(prompt):
        res = env.small(prompt, temperature=0.0)
        if "```python" in res:
            return res.split("```python")[1].split("```")[0].strip()
        return res.strip()

    # --- Strategy 1: Python Code Generation (Primary) ---
    # We provide a template to ensure the model knows it must print the result.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer to stdout. "
        "If the answer is a fraction, print it as 'a/b'. "
        "If it is a string, print it directly. "
        "Handle all calculations, logic, or transformations within the script. "
        "Use only the standard library.\n"
        "Return only the code block starting with ```python"
    )

    code = get_code(code_prompt)

    for attempt in range(3):  # Up to 3 Python execution attempts
        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Basic cleaning of common model artifacts
                    # If the model prints "The answer is 42", we want "42"
                    # But we must be careful not to over-clean.
                    return stdout
            
            # If we reach here, code failed or produced no output
            error_msg = res["stderr"] if res["stderr"] else "No output produced."
            code_prompt = (
                f"Original Task: {task}\n"
                f"Current Code:\n{code}\n"
                f"Error/Issue: {error_msg}\n\n"
                "Rewrite the Python code to fix this error and solve the task. "
                "Ensure it prints ONLY the final answer. Return only the code block starting with ```python"
            )
            code = get_code(code_prompt)
        except Exception:
            break

    # --- Strategy 2: Direct Reasoning (Fallback) ---
    # If code fails, the task might be linguistic or a simple riddle.
    # We use a CoT (Chain of Thought) approach to help the small model.
    
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Think step by step to find the correct answer. "
        "After your reasoning, provide the final answer on a new line "
        "starting with 'Final Answer: '. "
        "Ensure the final answer is exactly what is requested (e.g., a single word, a number, or a specific format)."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "Final Answer:" in reasoning_reply:
        # Extract everything after 'Final Answer:'
        ans = reasoning_reply.split("Final Answer:")[-1].strip()
        # Clean potential trailing punctuation if it's a single word/number
        if len(ans.split()) == 1:
            ans = ans.rstrip('.')
        return ans

    # --- Strategy 3: Final Hail Mary (Strict Output) ---
    # If all else fails, just ask for the answer directly.
    return env.small(f"Task: {task}\nAnswer only with the final result.", temperature=0.0).strip()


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
        "- Some tasks require precise math/fractions (dice/probability).\n"
        "- Some require string manipulation (reversing, Caesar ciphers).\n"
        "- Some are logic puzzles (family relations, counting legs).\n"
        "- Some require careful parsing of the small model's output.\n\n"
        "Improve the robustness of the code extraction, the error-correction loop, and the fallback reasoning strategy. "
        "Ensure that the Python approach is prioritized for anything involving numbers, logic, or transformations.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
