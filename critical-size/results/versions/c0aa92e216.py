
"""Version 3: Enhanced multi-strategy solver with robust extraction and error recovery."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")
        # The code is in the part after the first ```python and before the next ```
        # or the end of the string.
        for i in range(1, len(parts)):
            code_block = parts[i].split("```")[0].strip()
            try:
                compile(code_block, "agent.py", "exec")
                return code_block
            except:
                continue
    
    # Fallback to searching for 'def solve'
    import re
    match = re.search(r"(def solve\(.*?\):.*?)(?=\n\n|\Z)", reply, re.DOTALL)
    if match:
        return match.group(1).strip()
        
    # Last resort: just return the whole thing if it looks like code
    return reply.strip()


def solve(task, env):
    """
    Answer one task using a hierarchy of strategies:
    1. Python Execution: For math, logic, string manipulation, or complex algorithms.
    2. Chain-of-Thought Reasoning: For linguistic or relational logic.
    3. Direct Extraction: For simple pattern matching.
    """

    # --- STRATEGY 1: PYTHON EXECUTION ---
    # We use a very structured prompt to ensure the model provides a clean script.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "CRITICAL INSTRUCTIONS:\n"
        "1. The script must compute the answer and print it using `print(answer)`.\n"
        "2. The output must be ONLY the final answer, nothing else.\n"
        "3. If the answer is a fraction, print it as 'a/b'.\n"
        "4. If the answer is a list of words, print them as a comma-separated string (e.g., 'word1, word2').\n"
        "5. If the answer is a number, print just the number.\n"
        "6. Use only the standard library.\n"
        "7. Do not include any explanations or markdown in your response outside the code block."
    )

    # We use up to 2 calls for Python attempts to handle potential syntax/logic errors.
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
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Get the last non-empty line to avoid any accidental extra prints
                    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
                    if lines:
                        return lines[-1]
            else:
                # If stderr is present, we might still want to try parsing stdout 
                # if the error is just a warning, but usually we retry.
                pass
        except Exception:
            continue

    # --- STRATEGY 2: REASONING (CoT) ---
    # If Python fails or is unsuitable, use CoT.
    # We use a prompt that forces a very specific delimiter for the final answer.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. Show your reasoning clearly.\n"
        "After your reasoning, provide your final answer on a new line "
        "starting with 'FINAL_ANSWER: '. "
        "Ensure the final answer follows the exact format requested in the task "
        "(e.g., no units, specific casing, reduced fractions, or comma-separated lists)."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    # Try to find FINAL_ANSWER:
    if "FINAL_ANSWER:" in reasoning_reply:
        ans = reasoning_reply.split("FINAL_ANSWER:")[-1].strip()
        # Take only the first line in case the model added more text
        ans = ans.split('\n')[0].strip()
        # Clean up common formatting artifacts
        return ans.strip(' "\' .')

    # --- STRATEGY 3: FALLBACK ---
    # Direct request for the answer if CoT fails to provide the delimiter.
    fallback_reply = env.small(f"Task: {task}\nProvide only the final answer. No explanation.", temperature=0.0)
    # Clean the fallback response
    return fallback_reply.strip().strip(' "\' .')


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
