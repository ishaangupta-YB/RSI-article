
"""Version 2. Robust Python-first agent with error recovery and multi-step reasoning."""

import re

def extract_code(text):
    """Extracts Python code from markdown blocks."""
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    # Fallback: if no markdown, check if the whole text looks like code
    if "def " in text or "print(" in text:
        return text.strip()
    return None

def solve(task, env):
    """
    Attempts to solve the task using a Python-centric approach.
    The strategy is to force the small model to write a script that 
    calculates the answer, then uses the Python tool to execute it.
    """
    
    # Step 1: Attempt to solve via Python
    # We provide a very explicit system prompt to the small model.
    system_prompt = (
        "You are a Python programming assistant. Your goal is to solve the user's task "
        "by writing a complete, runnable Python script. The script MUST print the final "
        "answer to stdout. Use only the standard library. "
        "For math, use exact arithmetic or high precision. For strings, use Python's string methods. "
        "For logic, simulate the process. "
        "Always wrap your code in ```python blocks."
    )
    
    python_prompt = f"TASK: {task}\n\nWrite a Python script to solve this and print the result."
    
    response = env.small(python_prompt, system=system_prompt)
    code = extract_code(response)
    
    if code:
        # Try running the code
        res = env.python(code)
        if res["stderr"] == "":
            output = res["stdout"].strip()
            if output:
                # Clean up output: sometimes models print "The answer is 42"
                # We try to extract just the last line or the most likely answer part
                lines = output.splitlines()
                if lines:
                    # Attempt to return the last non-empty line
                    for line in reversed(lines):
                        if line.strip():
                            return line.strip()

        # If code failed or produced no output, try to fix it (Self-Correction)
        # We use the stderr to ask the model to fix the code.
        fix_prompt = (
            f"The previous Python code failed.\n"
            f"TASK: {task}\n"
            f"CODE:\n{code}\n"
            f"ERROR:\n{res['stderr']}\n\n"
            "Please provide a corrected Python script in a ```python block."
        )
        response = env.small(fix_prompt, system=system_prompt)
        code = extract_code(response)
        if code:
            res = env.python(code)
            if res["stderr"] == "":
                output = res["stdout"].strip()
                if output:
                    lines = output.splitlines()
                    for line in reversed(lines):
                        if line.strip():
                            return line.strip()

    # Step 2: Fallback to direct reasoning (if Python fails or is not suitable)
    # We use a more structured prompt for the fallback to avoid conversational filler.
    fallback_prompt = (
        f"Solve this task precisely. If it is a math, logic, or string task, "
        f"think step-by-step. Provide ONLY the final answer as the complete response. "
        f"Do not include explanations, 'The answer is', or any other text.\n"
        f"TASK: {task}"
    )
    
    # We use the small model's reasoning capability but keep it constrained.
    fallback_response = env.small(fallback_prompt, system="You are a precise answer engine. Output only the result.")
    
    # Final cleanup of the fallback response
    result = fallback_response.strip()
    # Remove common conversational prefixes if the model ignored the system prompt
    result = re.sub(r"^(The answer is|Result:|Answer:)\s*", "", result, flags=re.IGNORECASE)
    
    return result

def improve(source, report, env):
    """
    Analyzes the failure report and uses the large model to improve the agent's logic.
    """
    wrong = [r for r in report["results"] if not r["correct"]]
    
    analysis = "FAILURES:\n"
    for r in wrong:
        analysis += f"- Task: {r['task']}\n  Expected: {r['expected']}\n  Got: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n"
        "The agent uses a 'small' model (unreliable at math/spelling/logic) and a 'python' tool.\n"
        "The goal is to maximize the success rate by making the Python generation more robust.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + analysis + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Improve the system prompt for the small model to encourage better code.\n"
        "2. Implement a more robust code extraction and error-handling loop (retry with error).\n"
        "3. Ensure the fallback doesn't return conversational filler.\n"
        "4. If the task looks like it needs a specific type of code (e.g., math, permutations), "
        "instruct the model to use specific libraries or approaches.\n"
        "5. Return the complete, improved source code.\n"
    )
    
    new_source = env.big(prompt)
    
    # Use the extract function to ensure we only return the code block
    extracted = extract_code(new_source)
    if extracted:
        return extracted
    return new_source

