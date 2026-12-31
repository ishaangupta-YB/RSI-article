
import re
import ast

def extract_code(text):
    """Extracts Python code from a string, prioritizing code blocks."""
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    pattern = r"```\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    if any(k in text for k in ["print(", "import ", "def ", "=", "for "]):
        return text.strip()
    
    return None

def clean_answer(text):
    """
    Cleans the output to match expected formats.
    Handles list representations, hex strings, and whitespace.
    """
    if not text:
        return ""
    
    text = text.strip()
    
    # Handle Python list representations like ['a', 'b'] or ('a', 'b')
    if (text.startswith('[') and text.endswith(']')) or (text.startswith('(') and text.endswith(')')):
        try:
            lst = ast.literal_eval(text)
            if isinstance(lst, (list, tuple)):
                return ", ".join(map(str, lst))
        except:
            pass
            
    # If the output is a single value wrapped in quotes, strip them
    if (text.startswith("'") and text.endswith("'")) or (text.startswith('"') and text.endswith('"')):
        text = text[1:-1].strip()

    return text

def solve(task, env):
    """
    Solves a task using a prioritized strategy: 
    1. Python execution (for logic, math, and data manipulation).
    2. Direct small-model response (for simple text/decryption).
    """
    
    # Strategy 1: Code-first approach.
    # We use a very specific prompt to ensure the Python script is robust.
    prompt = (
        "Solve the following task by writing a Python code snippet.\n"
        "CRITICAL RULES:\n"
        "1. The code must be self-contained and use only the standard library.\n"
        "2. The final answer MUST be printed using print().\n"
        "3. If the answer is a list, print it as a comma-separated string (e.g., print(', '.join(result))).\n"
        "4. If the answer is a number, print the number directly.\n"
        "5. If the answer is a hex value, print it exactly as requested (e.g., print('0xeda')).\n"
        "6. Do not include any extra text in the print statement.\n\n"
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
                "Please provide corrected Python code. Ensure the print() statement outputs ONLY the raw answer."
            )
        
        reply = env.small(current_prompt, temperature=0.0)
        last_code = extract_code(reply)
        
        if not last_code:
            # If no code block, the model might have just answered. 
            # We'll treat this as a failed code attempt and move to fallback.
            last_error = "No valid Python code block found."
            continue

        res = env.python(last_code)
        
        if res["stderr"] == "":
            stdout = res["stdout"].strip()
            if stdout:
                # Success!
                return clean_answer(stdout)
            else:
                last_error = "The script ran but produced no output (stdout was empty)."
        else:
            last_error = res["stderr"]

    # Strategy 2: Direct Answer approach.
    # Used if code generation fails or is inappropriate for the task.
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide the final answer and NOTHING ELSE. "
        "No explanations, no preamble, no conversational filler. "
        "Just the raw answer (e.g., the word, the number, or the hex value)."
    )
    fallback_reply = env.small(fallback_prompt, temperature=0.0)
    
    return clean_answer(fallback_reply)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])

    prompt = (
        "You are an expert developer improving an AI agent. "
        "The current agent is failing on specific task types. "
        "Analyze the failures and improve the `solve` and `clean_answer` logic.\n\n"
        "FAILURE ANALYSIS:\n"
        "1. List Formatting: The model failed to reverse a list correctly or format it as 'item1, item2'.\n"
        "2. Logic/Math: The model returned 'Hello, World!' instead of a number for a binary string swap task.\n"
        "3. Hex/Formatting: The model returned 'eda' instead of '0xeda'.\n"
        "4. Decryption: The model returned an empty string for a Caesar cipher task.\n\n"
        "IMPROVEMENT GOALS:\n"
        "- Improve the Python prompt to explicitly demand specific formats (comma-separated for lists, 0x prefix for hex).\n"
        "- Strengthen `clean_answer` to handle more edge cases.\n"
        "- Ensure `solve` uses the 3 attempts effectively to debug code.\n"
        "- If the small model is hallucinating (like 'Hello, World!'), the code-generation approach must be more robust.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE CASES:\n" + cases + "\n\n"
        "Return the complete new file in one ```python code block."
    )
    
    improved_code = env.big(prompt)
    extracted = extract_code(improved_code)
    return extracted if extracted else improved_code
