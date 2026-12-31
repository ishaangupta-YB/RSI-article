
"""Version 3: Advanced multi-strategy solver with enhanced Python execution, robust regex extraction, and intelligent fallback."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Look for python code blocks specifically
    python_blocks = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
    if python_blocks:
        # Check if the first block contains the necessary functions
        for block in python_blocks:
            if "def solve" in block and "def improve" in block:
                return block
        return python_blocks[0]
    
    # Fallback to any code block if python blocks aren't found
    all_blocks = re.findall(r"```\s*(.*?)\s*```", reply, re.DOTALL)
    for block in all_blocks:
        if "def solve" in block and "def improve" in block:
            return block
    
    # If no blocks, check if the whole reply is code
    if "def solve" in reply and "def improve" in reply:
        return reply
        
    if all_blocks:
        return all_blocks[0]
    
    raise ValueError("no code block found in the reply")

def solve(task, env):
    """
    Answer one task using a hierarchy of strategies:
    1. Python Execution: The primary method for math, logic, and computation.
    2. Chain-of-Thought (CoT) Reasoning: For linguistic or relational logic.
    3. Direct Extraction/Fallback: For simple pattern matching.
    """

    # --- STRATEGY 1: PYTHON EXECUTION ---
    # We prioritize Python for anything that looks like math, logic, or data processing.
    # We use a very explicit prompt to ensure the model produces a script that prints the answer.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print the final answer as the very last line of output. "
        "Rules:\n"
        "- Use only the standard library.\n"
        "- For math/probability, calculate it precisely.\n"
        "- For fractions, print as 'a/b'.\n"
        "- For lists/strings, print the exact required format.\n"
        "- Do not include any text, explanations, or other print statements in the output."
    )

    # We use 2 calls for Python attempts to allow for self-correction if the first fails.
    for attempt in range(2):
        script_reply = env.small(python_prompt, temperature=0.0)
        
        # Robust code extraction
        code_match = re.search(r"```python\s*(.*?)\s*```", script_reply, re.DOTALL)
        if not code_match:
            code_match = re.search(r"```\s*(.*?)\s*```", script_reply, re.DOTALL)
        
        code = code_match.group(1).strip() if code_match else script_reply.strip()
        
        if not code or "def solve" in code: # If it just repeats the template
            continue

        try:
            res = env.python(code)
            # If there's no stderr, we assume success
            if not res.get("stderr"):
                stdout = res.get("stdout", "").strip()
                if stdout:
                    # Take the last non-empty line
                    lines = [l.strip() for l in stdout.splitlines() if l.strip()]
                    if lines:
                        return lines[-1]
            else:
                # If it failed, we can try to feed the error back in the second attempt
                python_prompt += f"\n\nYour previous code failed with error: {res['stderr']}. Please fix it."
        except Exception:
            continue

    # --- STRATEGY 2: REASONING (CoT) ---
    # If Python fails (e.g., the task is purely linguistic or the model failed to write code), 
    # use the remaining call for reasoning.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. "
        "After your reasoning, provide the final answer on a new line "
        "starting with 'FINAL_ANSWER: '. "
        "The answer must strictly follow the requested format (e.g., if it asks for a single word, "
        "provide only that word; if it asks for a fraction, provide 'a/b')."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    # Robust extraction of FINAL_ANSWER
    if "FINAL_ANSWER:" in reasoning_reply:
        ans_part = reasoning_reply.split("FINAL_ANSWER:")[-1].strip()
        # Take only the first line in case the model added more text
        ans = ans_part.split('\n')[0].strip()
        # Clean common wrapping characters
        return ans.strip(' "\'').strip(',')

    # --- STRATEGY 3: FALLBACK ---
    # Last ditch effort: direct answer request.
    fallback_reply = env.small(f"Task: {task}\nProvide only the final answer.", temperature=0.0)
    return fallback_reply.strip().strip(' "\'').strip(',')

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
        "   - Using Regex for more robust code and answer extraction.\n"
        "   - Improving the Python prompt to handle math, fractions, and specific formats.\n"
        "   - Handling the 3-call limit better (e.g., using the error from a failed Python run to retry).\n"
        "   - Ensuring the extraction of 'FINAL_ANSWER' is clean and handles trailing punctuation.\n"
        "3. Ensure `improve` and `extract` remain functional.\n\n"
        "Return the complete code in a single ```python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    improved_code_raw = env.big(prompt)
    return extract(improved_code_raw)
