
"""Version 2. Improved solve() using robust code extraction, better error recovery, and a multi-strategy approach."""

import re

def extract_code(text):
    """Extracts Python code from a string, looking for markdown blocks."""
    # Try to find content between ```python and ```
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # Fallback: look for any ``` blocks
    pattern = r"```\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        content = match.group(1).strip()
        if "def " in content or "import " in content or "print(" in content or "=" in content:
            return content
            
    # Fallback: if the whole text looks like code (contains common Python patterns)
    if any(kw in text for kw in ["import ", "print(", "def ", "if __name__"]):
        return text.strip()
    
    return None

def solve(task, env):
    """
    Solve the task using a prioritized strategy:
    1. Python Execution (for math, logic, and complex reasoning).
    2. Direct Answer (if the model provides one).
    3. Refined Python (if the first attempt fails).
    """
    
    # Strategy 1: Force a Python script to solve the task.
    # We instruct the model to use Python for reasoning to avoid mental math errors.
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script must perform all necessary calculations, logic, or simulations "
        "and print ONLY the final answer as its standard output.\n\n"
        "TASK: " + task + "\n\n"
        "Python script:"
    )

    for attempt in range(3):
        reply = env.small(prompt, temperature=0.0)
        code = extract_code(reply)
        
        if code:
            # We add a small wrapper to ensure we catch the output easily if they didn't print
            # but the prompt asks for print, so we assume they will.
            res = env.python(code)
            if res["stderr"] == "":
                output = res["stdout"].strip()
                if output:
                    # Clean up output: sometimes models print "The answer is 42"
                    # We try to find the last word or a number-like string
                    lines = output.splitlines()
                    last_line = lines[-1].strip()
                    # If the last line contains a lot of text, we might need to be careful,
                    # but usually, for these tasks, the model is instructed to print just the answer.
                    return last_line
            else:
                # Error in code, refine prompt
                prompt = (
                    "Your Python script failed with an error. Fix it.\n"
                    "ERROR: " + res["stderr"] + "\n"
                    "CODE:\n" + code + "\n\n"
                    "Provide the corrected Python script. Print ONLY the final answer."
                )
        else:
            # If no code was found, the model might have just answered.
            # Check if the reply itself is a potential answer.
            # We'll try to treat the reply as the answer, but we'll use the next iteration 
            # to try harder if it's clearly not a simple answer.
            if len(reply.split()) < 10: # Likely a direct answer
                return reply.strip()
            
            prompt = (
                "You did not provide a Python script. Please write a Python script "
                "to solve this task and print the result. "
                "TASK: " + task
            )

    # Strategy 2: If code fails, try a direct question as a last resort.
    # We use a more specific prompt to avoid conversational filler.
    fallback_prompt = (
        "Provide the exact answer to the following task. "
        "Do not include any explanation, just the answer.\n\n"
        "TASK: " + task
    )
    final_reply = env.small(fallback_prompt, temperature=0.0)
    return final_reply.strip()


def improve(source, report, env):
    """Analyze failures and improve the solver's logic or prompting."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])

    prompt = (
        "You are an expert AI developer. You are improving a self-improving agent.\n"
        "The current version's `solve` function uses Python to solve tasks but failed on some.\n\n"
        "ANALYSIS OF FAILURES:\n" + cases + "\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "GOAL:\n"
        "1. Improve `extract_code` to be more robust at finding Python code in messy responses.\n"
        "2. Improve the `solve` loop to better handle cases where the model provides text instead of code.\n"
        "3. Ensure that if the Python script produces output like 'The answer is 42', we extract '42'.\n"
        "4. Make the prompting more aggressive about using Python for math and logic.\n\n"
        "Return the complete new source code in a single ```python block."
    )
    
    # Use the big model to reason about the improvements
    improved_code_raw = env.big(prompt)
    
    # The big model might wrap the code in markdown.
    import re
    match = re.search(r"```python\s*(.*?)\s*```", improved_code_raw, re.DOTALL)
    if match:
        return match.group(1).strip()
    return improved_code_raw.strip()
