"""Version 3. Improved solve() using a more robust reasoning-first approach, 
better code extraction, and multi-step verification."""

import re

FENCE = "`" * 3

def extract_code(text):
    """Extracts a single python code block from a string."""
    # Look for ```python ... ``` or ``` ... ```
    pattern = r"```(?:python)?\s*(.*?)\s*```"
    matches = re.findall(pattern, text, re.DOTALL)
    for match in matches:
        try:
            compile(match, "<string>", "exec")
            return match
        except Exception:
            continue
    # Fallback: if no blocks, try to find anything that looks like a function definition
    if "def solve" in text:
        # Try to find the start of the function to the end of the file
        start = text.find("def solve")
        return text[start:]
    return None

def solve(task, env):
    """
    Improved solve strategy:
    1. Attempt to solve using a 'Think-then-Code' approach via Python.
    2. Use a scratchpad-style prompt to force the small model to reason.
    3. If code fails, use the error to debug.
    4. If code is not viable, use a direct answer attempt with strict formatting.
    """

    def run_python(code):
        # Clean code if it contains markdown or leading/trailing text
        code = extract_code(code)
        if not code:
            # If extract_code failed, the code might just be the string itself
            code = code.strip()
            try:
                compile(code, "<string>", "exec")
            except:
                return None, "Could not parse code"
        
        try:
            res = env.python(code)
            if res["stderr"] and not res["stdout"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Strategy 1: Reasoning + Code
    # We ask the model to think step-by-step and then write a script.
    # This helps with math, logic, and base conversions.
    prompt_code = (
        f"Task: {task}\n\n"
        "Step 1: Think step-by-step about the logic required to solve this.\n"
        "Step 2: Write a Python script that implements this logic.\n"
        "The script must print ONLY the final answer to stdout.\n"
        "For math/probability, use high precision or the Fraction module.\n"
        "For base conversions, use int(val, base) and bin/hex/etc.\n"
        "For strings, use standard string methods.\n"
        "Format your response as:\n"
        "REASONING: <your thought process>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    response = env.small(prompt_code, temperature=0.0)
    
    # Try to extract code from the response
    code_part = extract_code(response)
    
    if code_part:
        output, error = run_python(code_part)
        if output is not None:
            # Basic cleanup of output (e.g., if it prints "The answer is 5")
            # But we prefer the exact output if it's just a number/string.
            return output
        
        # If code failed, try one debug attempt
        debug_prompt = (
            f"Task: {task}\n"
            f"Previous Code:\n{code_part}\n"
            f"Error encountered: {error}\n\n"
            "Please fix the code and provide the corrected version in a python code block. "
            "Ensure the final answer is printed to stdout."
        )
        response = env.small(debug_prompt, temperature=0.0)
        code_part = extract_code(response)
        if code_part:
            output, error = run_python(code_part)
            if output is not None:
                return output

    # Strategy 2: Direct Answer (Fallback)
    # If code generation fails or is clearly not working, ask for the answer directly.
    # We use a very strict prompt to avoid "The answer is..."
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanations, no preamble, no 'The answer is'. "
        "Just the value/string/number."
    )
    
    # We try one more time with a different instruction if the first fallback is too wordy
    direct_answer = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Heuristic: If the answer contains common conversational filler, try to strip it
    fillers = ["The answer is", "Result:", "Answer:", "The result is"]
    for filler in fillers:
        if direct_answer.lower().startswith(filler.lower()):
            direct_answer = direct_answer[len(filler):].strip(": ").strip()
            
    # Final check: if the small model returned something like "All test cases passed!" 
    # (which happened in the logs), it's a failure.
    if "test cases passed" in direct_answer.lower() or "correct" in direct_answer.lower():
        # This usually means the model thought it was writing a test script.
        # We fallback to a very minimal prompt.
        return env.small(f"Solve this: {task}. Return ONLY the answer.", temperature=0.0).strip()

    return direct_answer


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n"
        "The current agent uses a 'Reasoning + Code' approach but failed on several tasks.\n\n"
        "ANALYSIS OF FAILURES:\n"
        "- Formatting: Some outputs contained conversational filler (e.g., 'All test cases passed!').\n"
        "- Logic: Some math/logic tasks were handled incorrectly by the small model's direct response.\n"
        "- Extraction: The code extraction might need to be more robust.\n"
        "- Complexity: Probability and base conversion tasks need precise Python implementation.\n\n"
        "TASKS FAILED:\n" + cases + "\n\n"
        "GOAL:\n"
        "1. Improve the 'solve' function to be more resilient to the small model's verbosity.\n"
        "2. Ensure the Python code generation is prioritized for math/logic/base-conversion.\n"
        "3. Make the code extraction more robust using regex.\n"
        "4. Improve the 'fallback' logic to strip common conversational prefixes.\n"
        "5. Add a 'cleaning' step to the output of both code and direct answers.\n\n"
        "RULES:\n"
        "- Keep 'solve(task, env)' and 'improve(source, report, env)' signatures.\n"
        "- Use only the Python standard library.\n"
        "- Return the entire file in a single ```python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    # Use the big model to generate the improved code
    return extract_code(env.big(prompt))