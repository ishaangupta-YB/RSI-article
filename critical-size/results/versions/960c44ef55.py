
"""Version 3. Improved solve() with better parsing, smarter prompt engineering, and a multi-stage fallback strategy."""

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

def clean_answer(text):
    """
    Attempts to clean the output to match expected formats.
    Removes common artifacts like quotes, brackets, or conversational filler.
    """
    # Remove leading/trailing whitespace and quotes
    text = text.strip().strip("'").strip('"')
    
    # If it looks like a Python list representation (e.g., ['A', 'B']), convert it
    if text.startswith('[') and text.endswith(']'):
        try:
            # Use eval safely for simple list literals
            import ast
            lst = ast.literal_eval(text)
            if isinstance(lst, list):
                return ", ".join(map(str, lst))
        except:
            pass
            
    return text

def solve(task, env):
    """
    Solves a task by forcing the small model to write a Python script.
    Includes a refined prompting strategy and a robust fallback mechanism.
    """
    
    # Strategy 1: Code-first approach. 
    # We instruct the model to be extremely careful about the output format.
    prompt = (
        "Solve the following task by writing a Python code snippet.\n"
        "CRITICAL RULES:\n"
        "1. The code must be self-contained.\n"
        "2. Use 'print()' to output ONLY the final answer.\n"
        "3. The output must match the requested format (e.g., if a list is requested, print it as 'item1, item2').\n"
        "4. If the task is a logic/word puzzle, write code that simulates the logic or performs the manipulation.\n\n"
        "TASK: " + task + "\n\n"
        "Python code:"
    )

    last_error = ""
    last_code = ""
    
    for attempt in range(3):
        current_prompt = prompt
        if attempt > 0:
            current_prompt = (
                f"Your previous Python code failed or was incorrect.\n"
                f"Error/Issue: {last_error}\n"
                f"Previous Code:\n{last_code}\n\n"
                "Please provide the corrected Python code. Ensure the print() statement outputs ONLY the raw answer in the correct format."
            )
        
        reply = env.small(current_prompt, temperature=0.0)
        last_code = extract_code(reply)
        
        if not last_code:
            # If no code found, check if it's a direct answer
            if len(reply.strip()) < 100:
                return clean_answer(reply)
            else:
                last_error = "No valid Python code block found."
                continue

        res = env.python(last_code)
        
        if res["stderr"] == "":
            stdout = res["stdout"].strip()
            if stdout:
                # Success! We return the cleaned version of the stdout
                return clean_answer(stdout)
            else:
                last_error = "The script ran but produced no output (stdout was empty)."
        else:
            last_error = res["stderr"]

    # Strategy 2: If code fails, try a "Zero-Shot Direct" approach with stricter formatting instructions.
    # This is useful for simple relationship or word questions where code might be overkill.
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide the answer and NOTHING ELSE. No explanations, no preamble, no quotes. "
        "Just the final answer."
    )
    fallback_reply = env.small(fallback_prompt, temperature=0.0)
    
    # Final attempt to clean the fallback reply
    return clean_answer(fallback_reply)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])

    prompt = (
        "You are an expert developer improving an AI agent. "
        "The current agent (Version 3) uses a Python execution loop. "
        "The agent is failing on several specific fronts:\n"
        "1. Format Mismatch: It returns Python list strings (['a', 'b']) instead of comma-separated strings ('a, b').\n"
        "2. Over-answering: It returns 'Aiden to Amelia' instead of just 'son'.\n"
        "3. Logic/Math Errors: It fails on complex counting/swapping tasks.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- The `clean_answer` function is crucial. It needs to handle cases where the model outputs Python representations of lists or extra text.\n"
        "- The `solve` prompt must emphasize the *format* of the output (e.g., 'comma-separated' vs 'list').\n"
        "- If the small model's code outputs a list, we need to format it correctly before returning.\n"
        "- Ensure the `solve` function has a strong fallback for when code-generation fails, using a very strict 'answer only' prompt.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE CASES:\n" + cases + "\n\n"
        "Return the complete new file in one ```python code block."
    )
    
    improved_code = env.big(prompt)
    extracted = extract_code(improved_code)
    return extracted if extracted else improved_code
