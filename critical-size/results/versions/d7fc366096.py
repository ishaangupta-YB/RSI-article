
"""Version 2. Improved solve() with a robust code-execution loop, self-correction, and better extraction logic."""

FENCE = "`" * 3

def extract_code(text):
    """Extracts the first python code block found in the text."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    # Fallback: try to find anything that looks like a standalone code block
    if "```" in text:
        return text.split("```")[1].strip()
    return text.strip()

def solve(task, env):
    """
    Attempts to solve the task using a multi-stage approach:
    1. Generate a Python script to solve the task.
    2. If the script fails (syntax or logic), try to fix it using the error message.
    3. If coding fails entirely, fall back to a direct answer from the small model.
    """
    
    # Strategy: Use Python to solve the logic/math/base conversion/counting.
    # We tell the model to print ONLY the final answer.
    
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must be self-contained and use only the standard library. "
        "The script should perform all necessary logic (math, base conversion, counting, etc.). "
        "At the very end, print ONLY the final answer. No extra text, no explanations. "
        "Example: if the answer is 252, the last line should be `print(252)`."
    )

    # Attempt 1: Initial script generation
    script_reply = env.small(prompt, temperature=0.0)
    code = extract_code(script_reply)
    
    result = env.python(code)
    
    # Attempt 2: Self-correction if the script failed
    if result["stderr"] or not result["stdout"].strip():
        retry_prompt = (
            f"The previous Python script failed or produced no output.\n"
            f"Task: {task}\n"
            f"Script: {code}\n"
            f"Error: {result['stderr']}\n"
            "Please provide a corrected Python script. Print ONLY the final answer."
        )
        script_reply = env.small(retry_prompt, temperature=0.0)
        code = extract_code(script_reply)
        result = env.python(code)

    # If we have a valid stdout, return it
    if result["stdout"].strip():
        # Some models might print extra stuff despite instructions; 
        # however, the prompt is strict.
        return result["stdout"].strip().split('\n')[0]

    # Attempt 3: Direct answer if coding fails
    # We try to ask the model to be very concise.
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide only the final answer as requested. Do not include any explanation or extra text."
    )
    direct_answer = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Clean up common "The answer is..." prefixes if the model ignores instructions
    if "is " in direct_answer:
        # This is a bit naive but helps with "The answer is 252"
        parts = direct_answer.split("is ")
        if len(parts) > 1:
            direct_answer = parts[-1].strip()
    
    # Final cleanup of common markdown/quotes
    direct_answer = direct_answer.replace('"', '').replace("'", "").strip()
    
    return direct_answer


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
        "1. Math errors: The model might be doing mental math incorrectly. Python execution is key.\n"
        "2. Formatting: The model might be adding 'The answer is...' when a raw value is expected.\n"
        "3. Base conversion/Logic: Complex logic (like the Matilda/colleagues problem) requires careful step-by-step code.\n"
        "4. Extraction: The current extraction might be failing on non-standard markdown.\n\n"
        "IMPROVEMENT GOALS:\n"
        "- Strengthen the Python execution loop with a retry mechanism that includes the error message.\n"
        "- Improve the 'extract_code' function to be more robust.\n"
        "- Add a post-processing step to strip common conversational filler from the final answer.\n"
        "- Ensure the prompt for the small model is extremely explicit about the output format.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    improved_code_raw = env.big(prompt)
    
    # Use the existing extract logic to find the code block in the big model's response
    try:
        # We re-implement a simple version of extract here to avoid dependency on the old 'extract'
        if "```python" in improved_code_raw:
            return improved_code_raw.split("```python")[1].split("```")[0].strip()
        else:
            return improved_code_raw.strip()
    except:
        return improved_code_raw
