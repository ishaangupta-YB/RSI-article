
"""Version 3. Enhanced Python-first approach, improved extraction, and robust reasoning."""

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
    1. Python Code Generation: Heavily prioritized for math, logic, and transformations.
    2. Reasoning/CoT: Used for linguistic or when Python fails.
    3. Direct Answer: Final fallback.
    """

    def get_code(prompt):
        res = env.small(prompt, temperature=0.0)
        if "```python" in res:
            return res.split("```python")[1].split("```")[0].strip()
        return res.strip()

    # --- Strategy 1: Python Code Generation (Primary) ---
    # We provide a highly specific prompt to force the model to use Python for 
    # anything that looks like math, logic, or complex string manipulation.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "CRITICAL INSTRUCTIONS:\n"
        "- If the task involves math (fractions, probability, bases, arithmetic), use the 'fractions' module or integer math.\n"
        "- If the task involves logic or counting, simulate the scenario in code.\n"
        "- If the task involves string manipulation (reversing, ciphers), use Python string methods.\n"
        "- The script MUST print ONLY the final answer to stdout. No explanations.\n"
        "- For probabilities, if a fraction is requested, print it as 'a/b'.\n"
        "- For hex, use 'hex()' or format strings.\n"
        "Return only the code block starting with ```python"
    )

    code = get_code(code_prompt)

    # We allow up to 6 runs of Python to allow for iterative debugging.
    for attempt in range(6):
        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Basic cleaning: remove quotes or trailing punctuation from strings
                    # but keep them if they are part of the answer.
                    # We prioritize returning the raw stdout.
                    return stdout
            
            # Debugging loop
            error_msg = res["stderr"] if res["stderr"] else "No output produced."
            code_prompt = (
                f"Original Task: {task}\n"
                f"Current Code:\n{code}\n"
                f"Error/Issue: {error_msg}\n\n"
                "Rewrite the Python code to fix this error. Ensure it prints ONLY the final answer. "
                "Return only the code block starting with ```python"
            )
            code = get_code(code_prompt)
        except Exception:
            break

    # --- Strategy 2: Direct Reasoning (Fallback) ---
    # If Python fails, use Chain of Thought.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. "
        "After your reasoning, write 'Final Answer: ' followed by the exact answer. "
        "Ensure the format matches the requirement (e.g., 'a/b' for fractions, '0x...' for hex)."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "Final Answer:" in reasoning_reply:
        ans = reasoning_reply.split("Final Answer:")[-1].strip()
        # Remove trailing period if it's just a sentence terminator
        if ans.endswith('.') and len(ans) > 1 and not ans[-2].isdigit() and not ans[-2].isalpha():
             ans = ans[:-1]
        # Handle case where model might return "The answer is 42"
        if " " in ans and len(ans.split()) > 1:
            # If it's a sentence, try to find the last word/number
            parts = ans.split()
            if len(parts) > 1:
                # Check if the last part looks like a single value
                ans = parts[-1].rstrip('.')
        return ans

    # --- Strategy 3: Final Hail Mary ---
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
        + "\n\nImprove the 'solve' function. "
        "Focus on: \n"
        "1. Improving the Python prompt to handle fractions (use `fractions.Fraction`), hex, and base conversions.\n"
        "2. Increasing the number of Python execution attempts to 6 to allow for better self-correction.\n"
        "3. Making the fallback reasoning more robust at extracting the 'Final Answer'.\n"
        "4. Ensuring the code generation handles string manipulation tasks (like Caesar ciphers) correctly.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
