
"""Version 2. Improved solve() using a multi-step reasoning-to-code loop with verification."""

import re

FENCE = "`" * 3

def extract_code(text):
    """Extracts Python code from markdown blocks or raw text."""
    # Try to find code blocks first
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # If no blocks, try to find any block
    pattern_any = r"```\s*(.*?)\s*```"
    match = re.search(pattern_any, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # Fallback: if the text looks like a script (contains common keywords)
    if "print(" in text or "import " in text or "def " in text:
        return text.strip()
    
    return None

def solve(task, env):
    """
    Answer one task using a robust 'Chain of Thought -> Python -> Verify' loop.
    The small model is used to generate reasoning and code.
    The Python environment is used to execute the logic.
    """
    
    # Step 1: Generate a plan and code using the small model.
    # We prompt the model to think step-by-step and then write a script.
    # This helps with logic, math, and counting tasks.
    
    prompt = (
        "Task: " + task + "\n\n"
        "To solve this, follow these steps:\n"
        "1. Analyze the task and break it down into logical steps.\n"
        "2. Write a Python script that implements these steps to find the exact answer.\n"
        "3. The script must print ONLY the final answer on the last line.\n\n"
        "Provide your reasoning and then the Python code in a ```python block."
    )
    
    response = env.small(prompt, temperature=0.0)
    code = extract_code(response)
    
    # If no code was found, try a more aggressive extraction
    if not code:
        code = response.strip()
        # If it's just prose, try to ask for code specifically
        if "print(" not in code and "import " not in code:
            code_prompt = "Write a Python script to solve this task: " + task + ". Output only the result with print()."
            code_resp = env.small(code_prompt, temperature=0.0)
            code = extract_code(code_resp) or code_resp.strip()

    # Step 2: Execution and Error Correction Loop
    last_error = ""
    for attempt in range(3):
        if not code:
            break
            
        result = env.python(code)
        
        if result["stderr"]:
            last_error = result["stderr"]
            # Attempt to fix the code
            fix_prompt = (
                f"The previous Python code failed.\n"
                f"Code:\n{code}\n"
                f"Error: {last_error}\n"
                f"Please fix the code and provide only the corrected Python code in a ```python block."
            )
            code_resp = env.small(fix_prompt, temperature=0.0)
            code = extract_code(code_resp)
            if not code: break
            continue
        
        # If successful, check if we got a plausible answer
        stdout = result["stdout"].strip()
        if stdout:
            # Return the first non-empty line
            lines = [l for l in stdout.split('\n') if l.strip()]
            if lines:
                return lines[0]
    
    # Step 3: Final Fallback
    # If code fails, try to get the small model to answer directly without code.
    # We strip common conversational filler.
    fallback_prompt = f"Task: {task}\nAnswer with only the final result. No explanation."
    final_attempt = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Clean up common mistakes like "The answer is 5" -> "5"
    match = re.search(r"(\d+|0x[0-9a-fA-F]+|[a-zA-Z, ]+)", final_attempt)
    if match:
        return match.group(1).strip()
    
    return final_attempt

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
        + "\n\nIMPROVEMENT STRATEGY:\n"
        "1. The current version fails on complex logic (family relations), string manipulation (reversing), "
        "and multi-step math (dice probabilities, base conversion).\n"
        "2. Ensure the 'extract_code' function is extremely robust to different markdown styles.\n"
        "3. The 'solve' loop should handle cases where the small model provides reasoning before the code.\n"
        "4. If the code execution fails, the error correction prompt must be very clear.\n"
        "5. For math/logic, the Python script is the best way, so prioritize generating valid, executable code.\n"
        "6. Consider adding a 'cleaning' step to the stdout to remove extra characters or units if they weren't requested.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use big model to reason about improvements
    improved_source = env.big(prompt)
    return extract_code(improved_source) if extract_code(improved_source) else improved_source
