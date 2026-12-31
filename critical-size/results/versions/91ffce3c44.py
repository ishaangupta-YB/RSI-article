
"""Version 3. Enhanced solve() with an autonomous Python-execution loop and sophisticated fallback reasoning."""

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
    Improved solve() using a multi-stage strategy:
    1. Python-First: Attempt to solve via Python, treating it as a programming task.
       This includes a "Self-Correction" loop where the model debugs its own code.
    2. Logic/Reasoning Fallback: If Python fails, use a structured "Chain of Thought" 
       prompt to guide the small model through logical steps.
    3. Extraction: Robustly attempt to find the answer in the final output.
    """

    # --- STAGE 1: Python-Centric Approach ---
    # We instruct the model to write a script that is self-contained and prints the answer.
    python_prompt = (
        "Solve the following task by writing a complete Python script. "
        "The script must calculate the answer and print ONLY the final result to stdout. "
        "If the task is linguistic, use Python string methods to solve it. "
        "If the task is math/logic, use Python logic/math. "
        "TASK: " + task + "\n\n"
        "Python script:"
    )
    
    code = extract_code(env.small(python_prompt, temperature=0.0))
    
    # We allow up to 5 attempts to run and fix the code
    for attempt in range(5):
        res = env.python(code)
        stdout = res["stdout"].strip()
        stderr = res["stderr"].strip()
        
        if not stderr and stdout:
            # Success! Try to return the first line or the most plausible answer
            return stdout.split('\n')[0].strip()
        
        # If we failed, try to fix the code
        error_context = stderr if stderr else "The script ran but produced no output. Ensure you print the final answer."
        fix_prompt = (
            "The previous Python script failed to solve the task.\n"
            "TASK: " + task + "\n"
            "CODE:\n" + code + "\n"
            "ERROR/OUTPUT:\n" + error_context + "\n"
            "Please provide the corrected Python code. Output ONLY the code block."
        )
        code = extract_code(env.small(fix_prompt, temperature=0.0))

    # --- STAGE 2: Linguistic/Reasoning Fallback ---
    # If Python is not working (e.g., the model can't write the code for a cipher or a riddle),
    # we use a structured reasoning prompt.
    fallback_prompt = (
        "Task: " + task + "\n\n"
        "Instructions:\n"
        "1. Analyze the task carefully.\n"
        "2. Work through the problem step-by-step.\n"
        "3. Provide the final answer clearly at the end.\n"
        "4. The very last line should be the answer alone (e.g., 'Answer: [result]' or just '[result]').\n\n"
        "Step-by-step reasoning:"
    )
    
    fallback_res = env.small(fallback_prompt, temperature=0.3)
    
    # Attempt to extract the answer from the fallback response
    # We look for patterns like "Answer: X" or just the last non-empty line.
    lines = [l.strip() for l in fallback_res.split('\n') if l.strip()]
    if lines:
        last_line = lines[-1]
        # Clean up common prefixes
        for prefix in ["Answer:", "The answer is:", "Result:", "Final answer:"]:
            if last_line.lower().startswith(prefix.lower()):
                return last_line[len(prefix):].strip().strip(' .')
        return last_line.strip(' .')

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
        "You are an expert AI agent developer. Your goal is to improve the 'solve' function in the provided code "
        "to maximize its success rate across diverse tasks (math, logic, coding, linguistics, ciphers).\n\n"
        "Current performance report:\n"
        "Score: " + str(report["score"]) + "\n"
        error_analysis + "\n"
        "The current version failed on:\n"
        "1. Counting tasks (Math/Logic errors).\n"
        "2. Caesar Ciphers (Linguistic/String manipulation errors).\n"
        "3. Social logic/Relation problems (Reasoning errors).\n"
        "4. Algorithmic problems like binary string swaps (Complexity/Logic errors).\n\n"
        "IMPROVEMENT STRATEGIES:\n"
        "- Make the Python loop more aggressive. The model should use Python for *everything* possible, "
        "including string manipulation (ciphers) and logic puzzles.\n"
        "- Improve the extraction logic. If the small model outputs 'The answer is 4', 'solve' should return '4'.\n"
        "- The fallback should not just be a 'think step by step' prompt, but a structured prompt that forces "
        "the model to output a specific format that is easy to parse.\n"
        "- Ensure the Python code generation instructions explicitly tell the model to handle edge cases "
        "and print the final result clearly.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Return the complete improved source code in a single python code block."
    )
    
    return extract_code(env.big(prompt))
