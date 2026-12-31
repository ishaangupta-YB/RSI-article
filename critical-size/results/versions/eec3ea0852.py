
"""Version 2. Improved solve() with robust code extraction, multi-modal reasoning, and verification."""

FENCE = "`" * 3

def extract_code(text):
    """Robustly extract Python code from a string."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    # Fallback: look for def solve or similar
    lines = text.split('\n')
    code_lines = []
    started = False
    for line in lines:
        if "import" in line or "def " in line or "=" in line:
            started = True
        if started:
            code_lines.append(line)
    if code_lines:
        return "\n".join(code_lines)
    return None

def extract_answer(text):
    """Extract the final answer from various possible formats."""
    text = text.strip()
    # Check for common patterns
    for marker in ["Final Answer:", "Answer:", "Result:", "The answer is"]:
        if marker in text:
            ans = text.split(marker)[-1].strip()
            # Take only the first line or first meaningful chunk
            return ans.split('\n')[0].strip(' .')
    
    # If it's just a single line or the last line
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    if lines:
        return lines[-1].strip(' .')
    return text

def solve(task, env):
    """
    Solve tasks using a tiered approach:
    1. Try to write a Python script (best for math/logic/counting).
    2. If code fails, use a structured CoT prompt.
    3. Use a 'refinement' step if the first attempt is clearly wrong.
    """
    
    # --- STRATEGY 1: PYTHON CODE ---
    # We prompt the model to be very specific about the output.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script MUST print the final answer "
        "exactly as required (e.g., a number, a specific string, or a fraction) "
        "to stdout and nothing else. Use only the standard library.\n"
        "Example: if the answer is 'daughter', use print('daughter')."
    )
    
    # Attempt 1: Generate and run code
    res = env.small(code_prompt)
    code = extract_code(res)
    
    if code:
        run = env.python(code)
        if run["stderr"] == "" and run["stdout"].strip():
            ans = run["stdout"].strip().split('\n')[0].strip()
            # Basic check: if it's a number but looks like a float when it should be int, 
            # we might need to clean it, but we'll return it as is for now.
            return ans

    # --- STRATEGY 2: CHAIN OF THOUGHT ---
    # If code fails or isn't possible (linguistic), use CoT.
    # We use a more structured prompt to force a "Final Answer" marker.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Please solve this step-by-step. "
        "After your reasoning, provide the final answer on a new line "
        "starting with 'Final Answer: ' followed by the answer and nothing else.\n"
        "Example:\n"
        "Reasoning: ...\n"
        "Final Answer: 42"
    )
    
    # We have 3 calls to small. We used 1 for code. We have 2 left.
    cot_res = env.small(cot_prompt)
    ans = extract_answer(cot_res)
    
    # --- STRATEGY 3: REFINEMENT / VERIFICATION ---
    # If the answer looks like it might be a math error or we have a spare call, 
    # we can try a "Verify" step.
    # However, we'll use the 3rd call to try a different approach if the first CoT was messy.
    
    if "Final Answer:" not in cot_res and len(ans) > 50:
        # The model might have rambled. Let's try to extract more carefully or ask again.
        retry_prompt = f"The task was: {task}\nYour previous response was: {cot_res}\nExtract only the final answer from your response. If you cannot find it, provide the answer directly."
        retry_res = env.small(retry_prompt)
        ans = extract_answer(retry_res)

    return ans

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The goal is to maximize the score on unseen tasks.\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failed Tasks:\n" + cases + "\n\n"
        "Analysis of failures:\n"
        "- Math/Logic errors: The model might be hallucinating numbers. Python is better.\n"
        "- Extraction errors: The 'Final Answer' might not be parsed correctly.\n"
        "- Reasoning errors: The model might be jumping to conclusions.\n"
        "- Context errors: Relationships (like the 'Lucy' task) require careful parsing.\n\n"
        "Instructions:\n"
        "1. Improve 'extract_code' to be more resilient.\n"
        "2. Improve 'extract_answer' to handle more formats.\n"
        "3. Improve 'solve' to better decide between Python and CoT.\n"
        "4. If the task involves math or counting, prioritize Python.\n"
        "5. If the task is linguistic, use CoT but be very strict about the 'Final Answer' format.\n\n"
        "Return the complete new file in a single ```python block."
    )
    
    # Use big model to generate the improved code
    improved_code_raw = env.big(prompt)
    return extract_code(improved_code_raw) if "def solve" in improved_code_raw else improved_code_raw.strip("`").replace("python\n", "").strip()

# The actual extraction logic used by the system to get the code from the LLM response
def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except: continue
        if "def solve" in b: return b
    return blocks[0]
