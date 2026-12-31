
"""Version 2: Robust multi-strategy solver with improved error handling and extraction."""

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
    Answer one task using a hierarchy of strategies:
    1. Python Execution: For math, logic, string manipulation, or complex algorithms.
    2. Chain-of-Thought Reasoning: For linguistic or relational logic.
    3. Direct Extraction: For simple pattern matching.
    """

    # --- STRATEGY 1: PYTHON EXECUTION ---
    # We try to force the model to write a script. 
    # We use a very strict prompt to maximize the chance of a runnable script.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print the final answer as the very last line of output. "
        "Do not print any other text, explanations, or intermediate steps. "
        "Use only the standard library. If the answer is a fraction, print it as 'a/b'. "
        "If it is a hex value, print it exactly as requested (e.g., -0x123). "
        "If it is a list of words, print them as a comma-separated string."
    )

    # We have 3 calls total. We use up to 2 for Python attempts.
    for _ in range(2):
        script_reply = env.small(python_prompt, temperature=0.0)
        # Extract code from markdown blocks
        code = script_reply
        if "```python" in script_reply:
            code = script_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in script_reply:
            code = script_reply.split("```")[1].split("```")[0].strip()
        
        if not code:
            continue

        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Get the last non-empty line
                    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
                    if lines:
                        ans = lines[-1]
                        # Quick sanity check: if it's a math problem and the answer is a number, 
                        # we've likely succeeded.
                        return ans
        except Exception:
            continue

    # --- STRATEGY 2: REASONING (CoT) ---
    # If Python fails, we use the remaining call(s) to reason.
    # We ask for a specific format to make extraction easier.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. "
        "At the very end, provide your final answer on a new line "
        "starting with 'FINAL_ANSWER: '. "
        "Ensure the final answer matches the required format (e.g., no units, specific casing, etc.)."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "FINAL_ANSWER:" in reasoning_reply:
        ans = reasoning_reply.split("FINAL_ANSWER:")[-1].strip()
        # Clean up potential trailing punctuation or quotes
        return ans.split('\n')[0].strip().strip('"').strip("'")

    # --- STRATEGY 3: FALLBACK ---
    # If all else fails, try a direct request for the answer.
    fallback_reply = env.small(f"Task: {task}\nProvide only the final answer.", temperature=0.0)
    return fallback_reply.strip().strip('"').strip("'")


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
