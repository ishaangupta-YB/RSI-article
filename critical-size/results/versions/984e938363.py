
"""Version 2. Improved solve() with a robust Python-based execution loop, better error handling, and multi-attempt logic for both code and direct answers."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try alternative markdown style if the fence-based split fails
        if "```python" in reply:
            parts = [reply.split("```python")[1].split("```")[0]]
        else:
            raise ValueError("no file in the reply")
            
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]

def solve(task, env):
    """
    Solve tasks using a tiered approach:
    1. Attempt to generate and run a Python script (best for math, logic, conversions).
    2. If script fails or produces bad output, try a refined direct question.
    3. Use a 'cleaner' prompt to avoid conversational filler in the output.
    """
    
    # --- Strategy 1: Python Scripting ---
    # We ask the small model to write a script that prints the final answer.
    # We include instructions to handle specific edge cases like base conversions or probability.
    script_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must be self-contained and use only the standard library. "
        "It should perform all necessary calculations (math, base conversion, combinatorics, etc.). "
        "At the very end, use 'print(answer)' where 'answer' is the exact final result. "
        "The output must be ONLY the answer, no extra text. "
        "If the answer is a fraction, print it as 'numerator/denominator'. "
        "If the answer is a hex value, print it as '0x...'."
    )
    
    script_reply = env.small(script_prompt, temperature=0.0)
    
    # Try to extract and run the script up to 2 times with different extraction logic
    for attempt in range(2):
        code = ""
        if "```python" in script_reply:
            code = script_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in script_reply:
            code = script_reply.split("```")[1].split("```")[0].strip()
        else:
            code = script_reply.strip()

        if code:
            try:
                result = env.python(code)
                if result["stderr"] == "":
                    stdout = result["stdout"].strip()
                    if stdout:
                        # Basic check: if it's a conversational response, it's likely not a pure code result
                        if not (len(stdout) > 50 and any(word in stdout.lower() for word in ["the", "is", "answer"])):
                            return stdout
            except Exception:
                pass
        
        # If first attempt failed, try a more aggressive "code only" prompt
        if attempt == 0:
            script_prompt = "Provide only the Python code for this task, no markdown, no explanation: " + task
            script_reply = env.small(script_prompt, temperature=0.0)

    # --- Strategy 2: Direct Answer (Refined) ---
    # If coding fails, ask for the answer directly but emphasize "only the answer".
    # We use a slightly different prompt to avoid the "The answer is..." conversational style.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. Do not include any explanation, "
        "do not include 'The answer is', and do not include units unless requested. "
        "Just the value."
    )
    
    direct_reply = env.small(direct_prompt, temperature=0.0).strip()
    
    # Clean up common conversational prefixes if the model failed to follow instructions
    prefixes = ["The answer is ", "Answer: ", "The result is ", "Result: "]
    for p in prefixes:
        if direct_reply.lower().startswith(p.lower()):
            direct_reply = direct_reply[len(p):].strip()
            
    # If the direct reply is still too long/conversational, it might be a failure.
    # But we return it as a last resort.
    return direct_reply

def improve(source, report, env):
    """Analyze failures and improve the solve() logic or the prompting strategy."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Construct a detailed error report for the big model
    error_details = ""
    for r in wrong:
        error_details += f"\n- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI programmer. You are improving a self-improving agent.\n"
        "The agent's goal is to solve a variety of tasks (math, logic, coding, linguistics) using a small, weak model (env.small) and a Python interpreter (env.python).\n\n"
        "CURRENT SOURCE CODE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + error_details + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "1. Math/Logic: If the small model failed math, the Python script generation or extraction is likely flawed.\n"
        "2. Conversational Output: If 'GOT' contains sentences like 'The answer is...', the prompt needs better constraints or a post-processing cleaner.\n"
        "3. Formatting: If the answer should be a fraction or hex but came back as a float or string, improve the Python script instructions.\n"
        "4. Extraction: If the Python code wasn't found, improve the code extraction logic.\n\n"
        "INSTRUCTIONS:\n"
        "- Rewrite the 'solve' function to be more robust.\n"
        "- Improve the 'direct_prompt' and 'script_prompt' to be more forceful about 'ONLY the answer'.\n"
        "- Add better post-processing to clean up 'The answer is...' or other conversational fluff.\n"
        "- Ensure the extraction of Python code from the small model's response is highly resilient.\n"
        "- Return the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    improved_code_block = env.big(prompt)
    return extract(improved_code_block)
