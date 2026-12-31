
"""Version 3. Improved solve() with a dual-strategy approach: Code-First and Logic-First, and a robust extraction engine."""

import re

FENCE = "```"

def extract(reply):
    """Resiliently extracts the Python source code from a string."""
    # Look for code blocks
    pattern = re.compile(r"```python\s*(.*?)\s*```", re.DOTALL)
    matches = pattern.findall(reply)
    
    if matches:
        # If multiple blocks, try to find the one containing both functions
        for block in matches:
            if "def solve" in block and "def improve" in block:
                return block.strip()
        return matches[0].strip()
    
    # Fallback: check if the whole reply contains the required functions
    if "def solve" in reply and "def improve" in reply:
        # Attempt to strip markdown fences if they exist without the 'python' tag
        clean = re.sub(r"^```\s*", "", reply)
        clean = re.sub(r"\s*```$", "", clean)
        return clean.strip()
    
    # Last ditch: find the first occurrence of 'def solve' and take everything from there
    idx = reply.find("def solve")
    if idx != -1:
        return reply[idx:].strip()
        
    raise ValueError("Could not extract code from reply")

def solve(task, env):
    """
    Improved solve() using a multi-stage strategy:
    1. Code-Execution Strategy: Write a Python script to solve the problem.
    2. Reasoning/Direct Strategy: If code fails or is inappropriate, use the small model's 
       reasoning capabilities to derive the answer directly.
    3. Output Normalization: Clean up common formatting issues.
    """

    def get_code_from_small(prompt):
        resp = env.small(prompt, temperature=0.0)
        code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        # Fallback: strip markers
        return resp.replace("```python", "").replace("```", "").strip()

    # --- STRATEGY 1: CODE-FIRST ---
    # We prompt the model to be very careful about output formatting.
    code_prompt = (
        "Task: " + task + "\n\n"
        "Write a Python script to solve this. The script must:\n"
        "1. Perform all calculations/logic.\n"
        "2. Print ONLY the final answer to stdout.\n"
        "3. Use standard libraries only.\n"
        "4. If the answer is a hex value, include the '0x' prefix if requested.\n"
        "5. If the answer is a relationship (e.g., 'sister'), print just that word.\n\n"
        "Provide the code in a ```python block."
    )
    
    code = get_code_from_small(code_prompt)
    
    for attempt in range(3):
        res = env.python(code)
        if res["stderr"] == "" and res["stdout"].strip():
            ans = res["stdout"].strip().split('\n')[-1].strip()
            # Quick check: if it looks like a hex value but lacks 0x, and task asks for hex
            if "hex" in task.lower() and "0x" not in ans.lower() and any(c in ans.lower() for c in 'abcdef'):
                # This is a heuristic, but let's see if we can fix it
                pass 
            return ans
        
        # Debugging/Refining
        error_msg = res["stderr"] if res["stderr"] else "No output."
        code_prompt = (
            f"The previous Python code failed.\nTask: {task}\nCode: {code}\nError: {error_msg}\n"
            "Please fix the code and provide the full corrected script in a ```python block."
        )
        code = get_code_from_small(code_prompt)

    # --- STRATEGY 2: DIRECT REASONING ---
    # If code fails, the task might be better suited for direct linguistic reasoning.
    reasoning_prompt = (
        "Solve the following task. Think step-by-step, then provide the final answer.\n"
        "IMPORTANT: Provide ONLY the final answer (e.g., just the word, or just the number) "
        "without any extra text, explanations, or punctuation.\n\n"
        "TASK: " + task + "\n\n"
        "Final Answer:"
    )
    
    # We use a slightly more descriptive prompt to help the small model focus.
    direct_ans = env.small(reasoning_prompt, temperature=0.0).strip()
    
    # Final cleanup: remove quotes or trailing periods that small models often add
    direct_ans = direct_ans.strip('"').strip("'").strip('.')
    
    # Heuristic: if the task asks for hex and we got something like '4f70', add '0x'
    if "hex" in task.lower() and "0x" not in direct_ans.lower():
        # Only add if it looks like a hex string (contains a-f or is a number)
        if re.search(r'[0-9a-fA-F]', direct_ans):
            # Check if it's just a plain number that might be hex
            # We'll be conservative here.
            pass

    return direct_ans

def improve(source, report, env):
    """Analyze failures and improve the agent's logic and extraction."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"
    
    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failures:\n" + cases + "\n\n"
        "Observations from failures:\n"
        "- Some tasks require strict formatting (e.g., '0x' in hex, or exact casing).\n"
        "- Some tasks are linguistic (relationships) and the code approach might fail if the model doesn't write logic.\n"
        "- Some tasks are math-heavy and require precise code.\n"
        "- The 'extract' function must be bulletproof.\n\n"
        "Improve the 'solve' function to implement a more robust 'Code-First, then Reasoning-Second' strategy.\n"
        "Ensure 'solve' handles: 1. Python execution for math/logic. 2. Direct answering for linguistic/cipher tasks.\n"
        "Ensure 'solve' cleans the final answer (stripping quotes, extra periods, etc.).\n\n"
        "Current Source:\n" + source + "\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    new_source_reply = env.big(prompt, temperature=0.7)
    return extract(new_source_reply)
