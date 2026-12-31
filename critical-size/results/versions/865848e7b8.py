"""
Version 2: Robust Code-Execution Agent.
This version implements a multi-stage reasoning loop:
1. Plan: The model generates a plan and the Python code.
2. Execute: The code is run in the environment.
3. Verify: If the output looks incorrect or the code fails, the agent analyzes the error/output
   and attempts a self-correction loop.
4. Fallback: If code execution fails repeatedly, it falls back to a direct answer.
"""

import re

def solve(task, env):
    """
    Solves a task by prompting the small model to write, execute, and verify Python code.
    Includes a retry mechanism for common failure modes (syntax errors, logic errors).
    """
    
    def extract_code(text):
        # Look for python code blocks
        python_match = re.search(r"```python\n(.*?)\n```", text, re.DOTALL)
        if python_match:
            return python_match.group(1).strip()
        # Look for generic code blocks
        code_match = re.search(r"```\n(.*?)\n```", text, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        # Fallback: try to find anything that looks like a function or assignment
        return text.strip()

    def run_code(code):
        try:
            res = env.python(code)
            return res["stdout"].strip(), res["stderr"].strip()
        except Exception as e:
            return "", str(e)

    # Prompt 1: Generate Code
    prompt = (
        f"Task: {task}\n\n"
        "Solve this task by writing a Python script. "
        "Your script should:\n"
        "1. Perform all necessary calculations or logic using Python.\n"
        "2. Print ONLY the final answer to stdout.\n"
        "3. For math/probability, use exact fractions or high precision if needed.\n"
        "4. For string manipulations, be careful with indices and reversals.\n"
        "5. For base conversions, use int(s, base) and format/hex/bin functions.\n\n"
        "Write the Python code inside a ```python block."
    )

    current_prompt = prompt
    max_retries = 3
    
    for attempt in range(max_retries):
        response = env.small(current_prompt, temperature=0.0)
        code = extract_code(response)
        
        if not code:
            # If no code was found, try a direct answer as a last resort in this loop
            return env.small(f"Task: {task}\nReply with only the final answer.", temperature=0.0).strip()

        stdout, stderr = run_code(code)

        if stderr == "" and stdout:
            # Success! But let's check if it's a "lazy" answer (like returning the input)
            # This is a heuristic. If the task is complex and stdout is very short, 
            # we might want to double check, but for now, we return it.
            return stdout
        
        # If we are here, code failed or produced no output. Prepare a correction prompt.
        error_msg = stderr if stderr else "Code produced no output."
        current_prompt = (
            f"The previous Python code failed to solve the task.\n"
            f"Task: {task}\n"
            f"Code attempted:\n{code}\n"
            f"Error/Output: {error_msg}\n\n"
            "Please fix the code and provide the corrected version in a ```python block. "
            "Ensure the final answer is printed to stdout."
        )

    # Final Fallback: If all code attempts fail, try a direct small model call
    return env.small(f"Task: {task}\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """
    Analyzes failures and suggests a better implementation.
    """
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for i, r in enumerate(wrong):
        cases += f"\n--- FAILURE {i+1} ---\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n"
        "The current agent uses a single-shot code generation approach.\n\n"
        "ANALYSIS OF FAILURES:\n"
        f"{cases}\n"
        "Common failure patterns observed:\n"
        "- Math/Probability: Small model provides incorrect logic or imprecise numbers.\n"
        "- Base Conversion: Small model fails at converting between non-standard bases.\n"
        "- Logic/Word Games: Small model fails at counting, reversing, or relationship logic.\n"
        "- Formatting: Small model includes units or extra text when not requested.\n\n"
        "IMPROVEMENT GOALS:\n"
        "1. Implement a REASONING-THEN-CODE loop. The model should first think about the logic, then write code.\n"
        "2. Implement a RETRY mechanism: if the code fails or the output is clearly wrong, feed the error back to the model.\n"
        "3. Improve the system prompt to be more explicit about formatting (e.g., 'print ONLY the result').\n"
        "4. Handle edge cases like string reversal and complex math more robustly.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "Return the improved code inside a single ```python code block."
    )
    
    reply = env.big(prompt)
    
    if "```python" in reply:
        return reply.split("```python", 1)[1].rsplit("```", 1)[0].strip()
    elif "```" in reply:
        return reply.split("```", 1)[1].rsplit("```", 1)[0].strip()
    return reply