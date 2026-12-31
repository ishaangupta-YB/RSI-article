
"""Version 2. Improved solve() with robust code extraction, multi-stage prompting, and specific instruction for mathematical/logical tasks."""

import re

def extract_code(text):
    """Robustly extract Python code from a string containing markdown code blocks."""
    # Try to find content between ```python and ```
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # Fallback: try to find any content between ``` and ```
    pattern_any = r"```\s*(.*?)\s*```"
    match = re.search(pattern_any, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # Final fallback: if no blocks, return the text itself stripped (might be a single line)
    return text.strip()

def solve(task, env):
    """
    Answer one task. 
    Strategy:
    1. Force the small model to write a Python script.
    2. Instruct the script to handle specific formatting (hex, base, etc.) and logic.
    3. Run the script in env.python.
    4. If it fails, try a more aggressive "code-only" prompt.
    5. If it still fails, attempt a direct answer.
    """

    # Stage 1: Comprehensive instruction to write a script
    # We explicitly tell the model how to handle common pitfalls seen in reports.
    prompt_script = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. The script must:\n"
        "1. Perform all calculations, logic, or parsing exactly.\n"
        "2. Print ONLY the final answer to stdout (no explanations, no 'The answer is:').\n"
        "3. Handle specific requirements: \n"
        "   - If the answer is hex, use hex(value) but ensure it matches requested format (e.g., no '0x' if not requested, or specific signed notation).\n"
        "   - If the answer is a fraction, print it as 'numerator/denominator'.\n"
        "   - If the answer is a list, print it exactly as requested.\n"
        "   - Use math/fractions/itertools modules if needed.\n"
        "4. Wrap your code in a ```python block."
    )

    # Attempt 1
    reply = env.small(prompt_script)
    code = extract_code(reply)
    
    if code:
        res = env.python(code)
        if not res["stderr"] and res["stdout"].strip():
            # Success!
            return res["stdout"].strip()

    # Stage 2: If Stage 1 failed (likely because the model added conversational filler or failed to format),
    # try a very strict "Code-Only" prompt.
    prompt_strict = (
        f"Solve this: {task}\n"
        "Output ONLY a valid Python code block that prints the answer. "
        "No text before or after the code block. "
        "Example: ```python\nprint(42)\n```"
    )
    
    reply = env.small(prompt_strict)
    code = extract_code(reply)
    
    if code:
        res = env.python(code)
        if not res["stderr"] and res["stdout"].strip():
            return res["stdout"].strip()

    # Stage 3: If Stage 2 failed, the model might be struggling to write code.
    # Try to ask for the answer directly, but prompt it to think step-by-step internally 
    # (though we only get the final output).
    prompt_direct = (
        f"Solve this task and provide only the final answer: {task}\n"
        "Final answer only, no extra words."
    )
    
    reply = env.small(prompt_direct)
    # Clean up potential conversational debris from a direct answer
    return reply.strip().split('\n')[0]

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "The goal is to maximize the score of solve(task, env).\n\n"
        "CONSTRAINTS:\n"
        "- solve() must use env.small (max 3 calls, 400 tokens each).\n"
        "- solve() can use env.python (max 6 runs, 4 seconds each).\n"
        "- env.small is weak at math/logic but okay at writing code.\n"
        "- env.python is perfect at math/logic/parsing.\n\n"
        "REPORTS:\n"
        f"Score: {report['score']}\n"
        f"Failures:\n{cases}\n\n"
        "INSTRUCTIONS:\n"
        "1. Improve the code extraction logic (use regex).\n"
        "2. Improve the prompting strategy to ensure the small model writes code that handles formatting (hex, fractions, etc.).\n"
        "3. If the task requires specific formatting (like '0x3' vs '0x03' or '1/2'), the Python script should handle it.\n"
        "4. Ensure the fallback mechanism is robust.\n\n"
        "Return the complete new file in one ```python code block.\n\n"
        "YOUR CURRENT FILE:\n" + source
    )
    
    # Use big model to generate the improvement
    improved_code = env.big(prompt)
    # Extract the code block from the big model's response
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, improved_code, re.DOTALL)
    if match:
        return match.group(1).strip()
    return improved_code.strip()
