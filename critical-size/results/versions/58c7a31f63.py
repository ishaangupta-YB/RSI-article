
"""Version 2. Improved solve() with robust code extraction, multi-step reasoning, and a verification loop."""

FENCE = "`" * 3

def extract_code(text):
    """Robustly extracts Python code from a string."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    # Fallback: if the text looks like code (contains common keywords)
    if any(kw in text for kw in ["def ", "import ", "print(", "if __name__"]):
        return text.strip()
    return ""

def solve(task, env):
    """
    Answer one task using a multi-stage approach:
    1. Plan and Write: Generate a Python script to solve the problem.
    2. Execute: Run the script.
    3. Verify: If the script fails or the output seems suspicious, attempt a 'verification' pass.
    4. Fallback: Direct answer if code fails.
    """
    
    # Stage 1: Generate a Python script.
    # We use a very explicit prompt to minimize conversational filler and maximize logic.
    prompt = (
        "You are a Python expert. Solve the task by writing a complete Python script. "
        "The script must calculate the answer and print ONLY the final answer to stdout. "
        "If the task involves logic, relationships, or math, use Python to be precise. "
        "If the task is a text transformation (like reversing a list), use Python.\n\n"
        "TASK: " + task + "\n\n"
        "Write the Python code inside a ```python block."
    )
    
    response = env.small(prompt, temperature=0.0)
    code = extract_code(response)
    
    if code:
        res = env.python(code)
        if res["stderr"] == "":
            ans = res["stdout"].strip()
            if ans:
                # Basic heuristic: if the task was a math/logic question and 
                # the answer is a long float, it might be unformatted.
                # But for now, we return the first non-empty stdout.
                return ans

    # Stage 2: Refinement / Reflection.
    # If Stage 1 failed, we provide the error to the model and ask for a fix.
    error_context = f"The previous Python code failed or produced incorrect results.\nError/Output: {res.get('stderr', res.get('stdout', 'No output'))}"
    prompt_retry = (
        "TASK: " + task + "\n"
        "ERROR: " + error_context + "\n\n"
        "Please provide a corrected Python script. Ensure it handles all edge cases "
        "and prints ONLY the final answer. Use ```python blocks."
    )
    
    response = env.small(prompt_retry, temperature=0.0)
    code = extract_code(response)
    
    if code:
        res = env.python(code)
        if res["stderr"] == "":
            ans = res["stdout"].strip()
            if ans:
                return ans

    # Stage 3: Direct Answer (for tasks where Python might be overkill or the model struggles to code it).
    # This is a last resort.
    prompt_direct = (
        "Solve this task directly. Provide ONLY the final answer with no explanation.\n"
        "TASK: " + task
    )
    return env.small(prompt_direct, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS OF FAILURES:\n"
        "1. Math/Probability: The model might be giving float representations instead of fractions or integers.\n"
        "2. Logic/Relationships: The model might be failing to model the entities correctly.\n"
        "3. String manipulation: The model might be failing at simple reversals or ciphers.\n"
        "4. Complexity: Some tasks require more complex Python (like bitwise ops or combinatorial math).\n\n"
        "IMPROVEMENT STRATEGIES:\n"
        "- Improve the `extract_code` function to be extremely robust.\n"
        "- In `solve`, if the output is a float, check if the task expected a fraction or integer.\n"
        "- Try to prompt the model to 'think step by step' inside the Python comments to improve its internal logic before it writes the code.\n"
        "- For math tasks, suggest using the `fractions` module in the prompt.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improved source
    improved_source = env.big(prompt)
    return extract_code(improved_source)
