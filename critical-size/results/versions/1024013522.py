
"""Version 2. Improved solve() with robust code extraction, verification, and a more resilient execution loop."""

import re

def extract_code(text):
    """Extracts Python code from a string, prioritizing code blocks."""
    # Try to find content between ```python and ```
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # Fallback: try to find content between any ``` blocks
    pattern = r"```\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # Fallback: if no blocks, check if the text looks like code (contains common keywords)
    if any(k in text for k in ["print(", "import ", "def ", "=", "for "]):
        return text.strip()
    
    return None

def solve(task, env):
    """
    Solves a task by forcing the small model to write a Python script.
    The script must include the logic to solve the task and print the final answer.
    """
    
    # We use a prompt that explicitly demands a script and provides a template.
    # This helps the small model avoid conversational filler.
    prompt = (
        "Solve the following task by writing a Python code snippet. "
        "The code must be self-contained, perform all calculations, and use 'print()' "
        "to output ONLY the final answer. Do not include any explanations or text "
        "outside the code block.\n\n"
        "TASK: " + task + "\n\n"
        "Python code:"
    )

    last_error = ""
    
    for attempt in range(3):
        # If it's a retry, provide the error and the previous code
        current_prompt = prompt
        if attempt > 0:
            current_prompt = (
                f"Your previous Python code failed. Fix it.\n"
                f"Error: {last_error}\n"
                f"Previous Code:\n{last_code}\n\n"
                "Provide the corrected Python code that prints only the final answer."
            )
        
        reply = env.small(current_prompt, temperature=0.0)
        last_code = extract_code(reply)
        
        if not last_code:
            # If no code was found, the model might have just answered directly.
            # We'll try to treat the whole reply as a potential answer if it's short.
            if len(reply.strip()) < 50:
                return reply.strip()
            else:
                last_error = "No valid Python code block found in response."
                continue

        # Execute the code
        res = env.python(last_code)
        
        if res["stderr"] == "":
            stdout = res["stdout"].strip()
            if stdout:
                # Success!
                return stdout
            else:
                last_error = "The script ran but produced no output (stdout was empty)."
        else:
            last_error = res["stderr"]

    # Final fallback: if all code attempts fail, try one last direct question.
    # We ask the small model to be very concise.
    fallback_reply = env.small(f"Task: {task}\nAnswer with only the final value (no explanation):", temperature=0.0)
    return fallback_reply.strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])

    prompt = (
        "You are an expert developer improving an AI agent. "
        "The current agent (Version 2) uses a Python execution loop to solve tasks. "
        "It failed on several types of tasks:\n"
        "1. Logic/Counting (Elizabeth's friends)\n"
        "2. Bitwise/Hex (Signed integer arithmetic)\n"
        "3. String manipulation (Binary swaps)\n"
        "4. Complex counting (Animal legs)\n\n"
        "The core issue is likely that the small model's code is either incorrect, "
        "the prompt isn't forcing it to handle edge cases (like signedness or specific data structures), "
        "or the code extraction is failing.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Improve the 'solve' prompt to encourage the small model to define variables clearly.\n"
        "- For bitwise/math tasks, suggest it uses specific Python types or logic to handle signedness.\n"
        "- Ensure the error loop is extremely robust.\n"
        "- If the model fails to produce code, try to catch that more gracefully.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE CASES:\n" + cases + "\n\n"
        "Return the complete new file in one ```python code block."
    )
    
    # Use big model to generate the improvement
    improved_code = env.big(prompt)
    
    # Use the extraction logic to ensure we only return the code block
    extracted = extract_code(improved_code)
    return extracted if extracted else improved_code
