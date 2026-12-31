
"""Version 2. Improved solve() with a robust Python-first reasoning loop and improved error handling."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")[1:]
        blocks = []
        for p in parts:
            block = p.split("```")[0].strip()
            if "def solve" in block:
                return block
        return parts[0].split("```")[0].strip()
    return reply.strip()

def solve(task, env):
    """
    Improved solve() using a structured Python-first approach.
    1. Generates a Python script designed to compute the answer.
    2. Uses a 'scratchpad' approach within the script to handle reasoning.
    3. Implements a retry loop with error feedback.
    4. Falls back to direct small model answering if Python fails.
    """
    
    # We instruct the small model to write a script that performs the reasoning
    # and prints the final answer. We explicitly ask for a "thinking" process
    # within the code to leverage the Python environment for logic/math.
    
    def get_code(prompt_context):
        return env.small(prompt_context, temperature=0.0)

    def clean_code(code):
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0]
        elif "```" in code:
            code = code.split("```")[1].split("```")[0]
        return code.strip()

    # Initial attempt: generate code
    prompt = (
        "Write a Python script to solve this task. "
        "The script should perform all necessary calculations or logic (math, base conversion, string manipulation, etc.) "
        "and print ONLY the final answer to stdout. "
        "Include comments explaining your steps inside the code.\n\n"
        "TASK: " + task + "\n\n"
        "Python script:"
    )
    
    current_code = clean_code(get_code(prompt))
    
    # Execution loop
    for attempt in range(3):
        try:
            res = env.python(current_code)
            if res["stderr"] == "":
                ans = res["stdout"].strip()
                # Basic validation: if the output is empty, the code might have failed silently
                if ans:
                    return ans
            
            # If we are here, it failed or output was empty. Refine.
            error_msg = res["stderr"] if res["stderr"] else "No output produced."
            prompt = (
                "The previous Python script failed to solve the task.\n"
                "TASK: " + task + "\n"
                "CODE:\n" + current_code + "\n"
                "ERROR/OUTPUT:\n" + error_msg + "\n"
                "Rewrite the script to fix the error and ensure it prints ONLY the final answer."
            )
            current_code = clean_code(get_code(prompt))
        except Exception as e:
            # If the env.python call itself crashes
            break

    # Final Fallback: Direct Small Model
    # We try to prompt the model to be more careful about the specific task type
    fallback_prompt = (
        "Solve the following task. Provide ONLY the final answer, no explanation.\n"
        "TASK: " + task + "\n"
        "ANSWER:"
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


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
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The goal is to maximize the score of the 'solve' function.\n\n"
        "Current Performance:\n"
        "Score: " + str(report["score"]) + "\n"
        error_analysis +
        "\n" + env.doc + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "INSTRUCTIONS:\n"
        "1. Analyze why the previous version failed. (e.g., failed at math, failed at string logic, or failed to extract code).\n"
        "2. Improve the 'solve' function. Consider: \n"
        "   - Better prompting to force the small model to write 'thinking' code.\n"
        "   - More robust code extraction.\n"
        "   - Handling edge cases in Python output.\n"
        "   - Improving the fallback mechanism.\n"
        "3. Return the entire file in a single ```python block."
    )
    
    # Use big model to generate the improvement
    new_source = extract(env.big(prompt))
    return new_source
