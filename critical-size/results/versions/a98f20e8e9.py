
"""Version 2. Improved solve() with a robust self-correction loop, multi-stage prompting, and better code extraction."""

FENCE = "`" * 3

def extract_code(text):
    """Extracts Python code from a string, looking for markdown blocks."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    return text.strip()

def solve(task, env):
    """
    Solves a task using a multi-stage approach:
    1. Generate a Python script to solve the problem.
    2. Run the script and check for output.
    3. If it fails or errors, attempt to debug the script by feeding the error back.
    4. If coding fails, fallback to direct reasoning.
    """
    
    # Stage 1: Attempt to solve via Python script
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must: \n"
        "1. Perform all necessary logic, math, or string manipulations.\n"
        "2. Print ONLY the final answer string as the very last thing it does.\n"
        "3. Use only the Python standard library.\n"
        "If the task is a riddle or logic question, write a script that uses print() to output the answer."
    )
    
    script_reply = env.small(prompt, temperature=0.0)
    code = extract_code(script_reply)
    
    # Try running the code (up to 3 attempts with feedback)
    for attempt in range(3):
        result = env.python(code)
        
        if not result["stderr"] and result["stdout"].strip():
            # Success!
            return result["stdout"].strip()
        
        # If we failed, try to fix the code using the error message
        error_msg = result["stderr"] if result["stderr"] else "No output produced."
        feedback_prompt = (
            f"The previous Python code failed.\n"
            f"Task: {task}\n"
            f"Code:\n{code}\n"
            f"Error: {error_msg}\n\n"
            "Please provide a corrected version of the Python script. "
            "Output ONLY the code, no explanation."
        )
        script_reply = env.small(feedback_prompt, temperature=0.0)
        code = extract_code(script_reply)

    # Stage 2: Fallback to direct reasoning if coding fails
    # We ask the small model to think step by step and then provide the answer.
    # Since we can't see the "thought" process easily, we ask it to be concise.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. Do not include explanations, units, or extra text."
    )
    direct_answer = env.small(fallback_prompt, temperature=0.0).strip()
    
    # A final attempt to clean the answer (e.g., if it says "The answer is 5")
    # We use a very small model call to strip it if it's too long
    if len(direct_answer) > 50 or ":" in direct_answer:
        clean_prompt = f"Extract only the final answer from this text: '{direct_answer}'"
        direct_answer = env.small(clean_prompt, temperature=0.0).strip()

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
        + "\n\nANALYSIS:\n"
        "1. The model failed on math/counting (e.g., legs, dice probability).\n"
        "2. The model failed on logic/relationships (e.g., family trees).\n"
        "3. The model failed on string manipulation (e.g., Caesar cipher, reversing lists).\n"
        "4. The model failed on bitwise operations.\n"
        "5. The model failed on simple reasoning/extraction (e.g., fog bank).\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Improve the Python script generation: Ensure it handles edge cases and uses explicit logic.\n"
        "- Implement a retry loop with error feedback: If `env.python` returns a stderr, pass that error back to `env.small` to fix the code.\n"
        "- Robustness: Improve code extraction to be more resilient to different markdown formats.\n"
        "- Fallback: If code execution fails, use a more structured fallback prompt to get a direct answer.\n"
        "- For math/probability, the script should definitely use brute force or exact arithmetic to avoid small model errors.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the new source
    new_source_raw = env.big(prompt)
    
    # Use the extraction logic to find the code block in the big model's response
    import re
    match = re.search(r"```python\s*(.*?)\s*```", new_source_raw, re.DOTALL)
    if match:
        return match.group(1)
    return new_source_raw
