
"""Version 3: Enhanced multi-strategy solver with robust Python execution and extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")[1:]
        # Try to find the block that contains both solve and improve
        for p in parts:
            block = p.split("```")[0]
            if "def solve" in block and "def improve" in block:
                return block
        # Fallback to the first python block
        return parts[0].split("```")[0]
    
    # Fallback for generic markdown blocks
    import re
    blocks = re.findall(r"```(?:python)?\s*(.*?)\s*```", reply, re.DOTALL)
    for b in blocks:
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0] if blocks else reply


def solve(task, env):
    """
    Answer one task using a hierarchy of strategies:
    1. Python Execution: For math, logic, string manipulation, or complex algorithms.
    2. Reasoning (CoT): For linguistic or relational logic.
    3. Direct Extraction: For simple pattern matching.
    """

    # --- STRATEGY 1: PYTHON EXECUTION ---
    # We use a more explicit prompt to ensure the model understands it needs to calculate.
    # We also explicitly ask for the output format.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script MUST use the standard library. "
        "The script MUST print the final answer as the very last line of output. "
        "Do not include any other print statements, explanations, or text. "
        "Format requirements:\n"
        "- If the answer is a fraction, print it as 'a/b'.\n"
        "- If the answer is a decimal, print it with high precision.\n"
        "- If the answer is a list, follow the specific formatting requested in the task.\n"
        "- If the answer is a single word, print only that word."
    )

    # We use 2 calls for Python to allow for a "retry" if the first script fails or errors.
    for attempt in range(2):
        script_reply = env.small(python_prompt, temperature=0.0)
        
        # Robust code extraction
        code = ""
        if "```python" in script_reply:
            code = script_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in script_reply:
            code = script_reply.split("```")[1].split("```")[0].strip()
        else:
            code = script_reply.strip()

        if not code:
            continue

        try:
            res = env.python(code)
            # If there's a syntax error or runtime error in the script, we retry.
            if res["stderr"] and "SyntaxError" in res["stderr"]:
                continue
            
            stdout = res["stdout"].strip()
            if stdout:
                # Get the last non-empty line as the answer
                lines = [line.strip() for line in stdout.splitlines() if line.strip()]
                if lines:
                    return lines[-1]
            elif res["stderr"]:
                # If stdout is empty but stderr has content, it might be a runtime error
                continue
        except Exception:
            continue

    # --- STRATEGY 2: REASONING (CoT) ---
    # If Python fails or is unsuitable, we use CoT.
    # We instruct the model to be extremely careful with the final format.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. "
        "Pay extremely close attention to the requested output format (e.g., casing, punctuation, list style). "
        "At the very end, provide your final answer on a new line "
        "starting exactly with 'FINAL_ANSWER: '."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "FINAL_ANSWER:" in reasoning_reply:
        # Extract everything after the last occurrence of FINAL_ANSWER:
        ans = reasoning_reply.split("FINAL_ANSWER:")[-1].strip()
        # Take only the first line in case the model added more text
        ans = ans.split('\n')[0].strip()
        # Clean up common wrapping characters
        return ans.strip('"').strip("'").strip('.')

    # --- STRATEGY 3: FALLBACK ---
    # If all else fails, try a direct request for the answer.
    fallback_reply = env.small(f"Task: {task}\nProvide only the final answer.", temperature=0.0)
    return fallback_reply.strip().strip('"').strip("'").strip('.')


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" 
        for r in wrong
    )
    
    prompt = (
        "You are an expert AI agent developer. You are improving a self-improving agent.\n"
        "The current version has a score of " + str(report["score"]) + ".\n\n"
        "ANALYSIS OF FAILURES:\n" + cases + "\n\n"
        "INSTRUCTIONS:\n"
        "1. Analyze why the current solve() failed. Common reasons:\n"
        "   - Python script generation failed (syntax, logic, or bad extraction).\n"
        "   - The small model's reasoning was incorrect or formatted poorly.\n"
        "   - The answer extraction logic missed the target.\n"
        "   - The small model was asked to do something it couldn't (like math) without Python.\n"
        "2. Improve the `solve` function. Focus on:\n"
        "   - Better code extraction from the small model's response.\n"
        "   - Better handling of different answer types (fractions, hex, strings).\n"
        "   - More robust 'FINAL_ANSWER' extraction.\n"
        "   - Using the 3-call limit more intelligently.\n"
        "3. Ensure `improve` and `extract` remain functional.\n\n"
        "Return the complete code in a single ```python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    # Use the big model to generate the improved version
    improved_code_raw = env.big(prompt)
    return extract(improved_code_raw)
