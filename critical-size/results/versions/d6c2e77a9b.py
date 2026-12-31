
"""Version 2. Improved solve() with a robust reasoning-to-code loop, error correction, and multi-stage verification."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback if no markdown block is found
        return reply.strip()
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b: return b
        except: continue
    return blocks[0]

def solve(task, env):
    """
    A robust solver that uses a 'Plan-Code-Verify' loop.
    1. Generate a Python script to solve the task.
    2. If execution fails, analyze the error and retry.
    3. If code fails, attempt a direct reasoning step.
    """
    
    def run_script(code_prompt):
        # Attempt to get code from the small model
        response = env.small(code_prompt, temperature=0.0)
        # Extract code from markdown if present
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0].strip()
        elif "```" in response:
            code = response.split("```")[1].split("```")[0].strip()
        else:
            code = response.strip()
        
        # Clean up potential artifacts
        if code.startswith("python"): code = code[6:].strip()
        
        res = env.python(code)
        return res, code

    # --- Strategy 1: Python-First Approach ---
    # We ask the model to write a script that is self-contained.
    prompt_v1 = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must: \n"
        "1. Perform all necessary calculations or logic.\n"
        "2. Print ONLY the final answer as the last line of output.\n"
        "3. Use only the Python standard library.\n"
        "Example: If the task is 'What is 2+2?', the script should be 'print(2+2)'."
    )
    
    result, last_code = run_script(prompt_v1)
    
    if result["stderr"] == "" and result["stdout"].strip():
        return result["stdout"].strip()

    # --- Strategy 2: Error Correction ---
    # If the code failed, we feed the error back to the model.
    if result["stderr"]:
        prompt_v2 = (
            f"The following Python code failed to solve the task: {task}\n"
            f"Code:\n{last_code}\n"
            f"Error: {result['stderr']}\n\n"
            "Please fix the code and provide the complete corrected script. "
            "Print ONLY the final answer."
        )
        result, last_code = run_script(prompt_v2)
        if result["stderr"] == "" and result["stdout"].strip():
            return result["stdout"].strip()

    # --- Strategy 3: Direct Answer (Fallback) ---
    # If coding fails entirely, try to get the answer directly, 
    # but ask the model to think step-by-step first in a hidden way if possible.
    # Since we can't see the thinking, we just ask for the answer.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer. Do not include explanations. "
        "Return ONLY the exact answer string."
    )
    direct_answer = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Basic cleaning for common model artifacts
    for suffix in ["\n", ".", " ", "Answer: "]:
        if direct_answer.startswith(suffix):
            direct_answer = direct_answer[len(suffix):]
            
    return direct_answer

def improve(source, report, env):
    """Analyzes failures and improves the reasoning/coding strategy."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI developer. Your goal is to improve the 'solve' function in the provided script.\n"
        "The current version failed on several tasks. Analyze why.\n\n"
        "Common failure modes:\n"
        "1. Logic/Math errors: The small model's code was wrong or it didn't use code for math.\n"
        "2. Extraction errors: The script didn't print the answer clearly or the extractor failed.\n"
        "3. Complexity: The task required more sophisticated logic (like probability or counting) than the script provided.\n"
        "4. Formatting: The answer format didn't match the expected output (e.g., commas, fractions).\n\n"
        "Improvement ideas:\n"
        "- Implement a more robust code extraction mechanism.\n"
        "- Add a 'self-correction' loop where the error is passed back to the small model.\n"
        "- Improve the prompt to the small model to ensure it handles edge cases (like probability fractions or list reversals).\n"
        "- For counting tasks, suggest the model use a dictionary or list to track items.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "REPORTED FAILURES:\n" + cases + "\n\n"
        "Return the complete improved source code in a single ```python block."
    )
    
    # Use the big model to generate the improvement
    improvement_response = env.big(prompt)
    return extract(improvement_response)
