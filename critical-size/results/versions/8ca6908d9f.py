
"""Version 2. Improved solve() using a more robust code-first loop, better extraction, and a reasoning-enhanced prompt."""

FENCE = "`" * 3

def extract_code(text):
    """Extracts Python code from markdown blocks."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    return text.strip()

def solve(task, env):
    """
    Improved solve() strategy:
    1. Attempt to solve via Python code generation (Primary).
    2. The prompt encourages the model to write 'thought' comments and logic.
    3. If code fails, use the error to iterate.
    4. If code fails repeatedly, use a direct small-model call with a 'Chain of Thought' instruction.
    """
    
    # Attempt 1-3: Python Code Execution Loop
    # We explicitly ask for a script that handles logic, math, or string manipulation.
    code = ""
    last_error = ""
    
    for attempt in range(3):
        if attempt == 0:
            prompt = (
                "Solve the following task by writing a Python script. "
                "The script must print ONLY the final answer to stdout. "
                "If the task involves math, logic, or data manipulation, use Python to calculate it.\n\n"
                "TASK: " + task + "\n\n"
                "Python script:"
            )
        else:
            prompt = (
                "The previous Python script failed. Fix it. "
                "The script must print ONLY the final answer to stdout.\n\n"
                "TASK: " + task + "\n"
                "PREVIOUS CODE:\n" + code + "\n"
                "ERROR:\n" + last_error + "\n\n"
                "Corrected Python script:"
            )
        
        response = env.small(prompt, temperature=0.0)
        code = extract_code(response)
        
        try:
            # Check if code is actually valid python before running
            compile(code, "<string>", "exec")
            res = env.python(code)
            if res["stderr"] == "":
                ans = res["stdout"].strip()
                if ans:
                    # Basic check to see if we got something meaningful
                    # If stdout is empty, it's a failure
                    return ans
                else:
                    last_error = "The script ran but printed nothing. Ensure you print the final answer."
            else:
                last_error = res["stderr"]
        except Exception as e:
            last_error = str(e)

    # Fallback: Direct reasoning if code fails or is not suitable
    # We use a "Think step by step" instruction to improve the small model's accuracy.
    fallback_prompt = (
        "Solve this task. Think step by step internally, then provide the final answer. "
        "The final answer must be the ONLY thing in your response, or clearly marked. "
        "Actually, just provide the answer itself.\n\n"
        "TASK: " + task
    )
    
    # Try one last time with a very strict prompt
    final_attempt = env.small(fallback_prompt, temperature=0.0).strip()
    
    # If the small model returned a lot of text, we try to extract a single word or number
    # but for simplicity, we return the stripped result.
    return final_attempt

def improve(source, report, env):
    """
    Analyze the report and use the big model to generate a more robust version.
    """
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += (
                f"TASK: {r['task']}\n"
                f"EXPECTED: {r['expected']}\n"
                f"GOT: {r['got']}\n"
                f"ERROR: {r.get('error', 'None')}\n"
                "-------------------\n"
            )

    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The current 'solve' function is failing on various tasks (math, logic, string reversal, etc.).\n"
        "The goal is to maximize the score in 'env.trial()'.\n\n"
        "STRATEGIES TO CONSIDER:\n"
        "1. Code-First: Most tasks (math, base conversion, logic) are best solved by writing Python code. "
        "The small model is better at writing code than doing mental math.\n"
        "2. Robust Extraction: The small model often wraps code in markdown. Ensure 'extract_code' is bulletproof.\n"
        "3. Error Recovery: When 'env.python' returns an error, the prompt to the small model must be very clear about what went wrong.\n"
        "4. Fallback: If code fails, the fallback should encourage 'Chain of Thought' even if the model is small.\n"
        "5. Formatting: Ensure the script prints *only* the answer to avoid 'GOT' mismatches.\n\n"
        + env.doc
        + "\n\nCURRENT SOURCE:\n" + source
        + "\n\nREPORT:\n" + str(report)
        + "\n\nERROR ANALYSIS:\n" + error_analysis
        + "\n\nRewrite the entire file. Return the code in a single " + FENCE + "python block."
    )
    
    new_source_raw = env.big(prompt, temperature=0.7)
    
    # Use the same extraction logic to get the code block from the big model
    if "```python" in new_source_raw:
        return new_source_raw.split("```python")[1].split("```")[0].strip()
    elif "```" in new_source_raw:
        return new_source_raw.split("```")[1].split("```")[0].strip()
    return new_source_raw.strip()
