
"""Version 2. Enhanced solve() with robust code extraction, a multi-stage reasoning loop, and a fallback mechanism."""

FENCE = "`" * 3

def extract_code(text):
    """Extracts Python code from a string, prioritizing the most likely code block."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    return text.strip()

def solve(task, env):
    """
    Improved solve() using a more robust Python-centric reasoning loop.
    1. Attempt to solve using a Python script (best for math/logic).
    2. Use a 'Chain of Thought' approach within the Python script to improve small model accuracy.
    3. If Python fails, use a direct small model call with specific instructions.
    """
    
    # Attempt 1: Direct Python Code Generation with Chain of Thought instruction
    # We ask the model to write a script that first thinks step-by-step in comments
    # or variables, then calculates the result.
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script should: \n"
        "1. Define the problem variables.\n"
        "2. Perform step-by-step calculations or logical reasoning.\n"
        "3. Print ONLY the final answer to stdout.\n"
        "Do not include any text in the stdout other than the answer.\n\n"
        "TASK: " + task + "\n\n"
        "Python script:"
    )
    
    code = extract_code(env.small(prompt, temperature=0.0))
    
    for attempt in range(3):
        try:
            res = env.python(code)
            if res["stderr"] == "":
                ans = res["stdout"].strip()
                if ans:
                    return ans
                else:
                    # If stdout is empty, the code might have calculated but not printed.
                    # We try to force a print in the next iteration or fallback.
                    pass
            
            # If we are here, the code failed or produced no output.
            # Refine the code using the error/output.
            error_msg = res["stderr"] if res["stderr"] else "No output produced. Ensure you print the final result."
            fix_prompt = (
                "The following Python code failed to solve the task.\n"
                "TASK: " + task + "\n"
                "CODE:\n" + code + "\n"
                "ERROR/OUTPUT:\n" + error_msg + "\n"
                "Please provide only the corrected Python code. "
                "Ensure the final answer is printed using print()."
            )
            code = extract_code(env.small(fix_prompt, temperature=0.0))
        except Exception:
            break

    # Attempt 2: Fallback to direct small model answering with a "Think" instruction
    # This helps with linguistic/relational tasks where Python is overkill or awkward.
    fallback_prompt = (
        "Task: " + task + "\n"
        "Let's think step by step. "
        "First, analyze the task. Then, provide the final answer. "
        "Final answer must be the very last thing you write, and it should be just the answer itself."
    )
    
    # We use a slightly higher temperature for the fallback to allow for more creative reasoning
    fallback_res = env.small(fallback_prompt, temperature=0.2)
    
    # Try to extract the last line/word in case it provided reasoning
    lines = [l.strip() for l in fallback_res.split('\n') if l.strip()]
    if lines:
        # Often the answer is the last non-empty line
        return lines[-1].strip(' .')

    return fallback_res.strip()


def improve(source, report, env):
    """Write a better version of this file."""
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
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + 
        error_analysis +
        "\n\nCRITICAL IMPROVEMENT AREAS:\n"
        "1. The model failed on simple spelling/reversal tasks (likely due to empty output).\n"
        "2. The model failed on math/logic tasks (likely due to poor code generation or lack of calculation).\n"
        "3. The model failed on relationship tasks (likely due to lack of reasoning).\n\n"
        "Improve the 'solve' function to be more resilient. Ensure it handles cases where 'env.python' returns empty output. "
        "Make the code extraction more robust and the fallback mechanism smarter. "
        "If Python is not the right tool, the fallback must be very strong."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract_code(env.big(prompt))
