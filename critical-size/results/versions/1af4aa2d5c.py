
"""Version 4. Improved solve() with robust code execution, smarter formatting, and a 'self-correction' loop."""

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
    Attempts to clean the output to match expected formats.
    Handles list representations, extra quotes, and trailing punctuation.
    """
    if not text:
        return ""
    
    text = text.strip()
    
    # Remove leading/trailing quotes if they wrap the whole string
    if (text.startswith("'") and text.endswith("'")) or (text.startswith('"') and text.endswith('"')):
        text = text[1:-1].strip()

    # Handle Python list/tuple representations
    if (text.startswith('[') and text.endswith(']')) or (text.startswith('(') and text.endswith(')')):
        try:
            # Use literal_eval to safely parse the list/tuple
            val = ast.literal_eval(text)
            if isinstance(val, (list, tuple)):
                # Convert to comma-separated string as often required
                return ", ".join(map(str, val))
        except:
            pass
            
    return text

def solve(task, env):
    """
    Solves a task using a code-centric approach with a structured retry loop.
    """
    
    # The core strategy is to force the small model to write a script that 
    # calculates the answer and prints it clearly.
    
    prompt_template = (
        "Task: {task}\n\n"
        "Instructions:\n"
        "1. Write a Python script to solve this task.\n"
        "2. The script must print the final answer using 'print()'.\n"
        "3. The output must be the raw answer only (e.g., a number, a single word, or a comma-separated list).\n"
        "4. Do not include any explanation in the print statement.\n\n"
        "Python code:"
    )

    last_error = ""
    last_code = ""
    
    # Attempt 1-3: Code Generation and Execution
    for attempt in range(3):
        if attempt == 0:
            current_prompt = prompt_template.format(task=task)
        else:
            current_prompt = (
                f"Task: {task}\n"
                f"Your previous code failed or produced the wrong answer.\n"
                f"Error/Issue: {last_error}\n"
                f"Previous Code:\n{last_code}\n\n"
                "Please provide corrected Python code. Ensure the print() output is exactly the answer."
            )
        
        reply = env.small(current_prompt, temperature=0.0)
        last_code = extract_code(reply)
        
        if not last_code:
            # If no code is found, try to treat the reply as a direct answer
            # but only if it's short and doesn't look like conversational filler.
            if len(reply.strip()) < 50 and not any(word in reply.lower() for word in ["here", "is", "the"]):
                return clean_answer(reply)
            else:
                last_error = "No Python code block found in response."
                continue

        # Run the extracted code
        res = env.python(last_code)
        
        if res["stderr"] == "":
            stdout = res["stdout"].strip()
            if stdout:
                # Check if stdout is just a single character or empty-looking
                # If it's a valid answer, return it.
                return clean_answer(stdout)
            else:
                last_error = "The script ran but printed nothing."
        else:
            last_error = res["stderr"]

    # Final Fallback: Direct Questioning
    # If code fails, ask the model to just give the answer directly.
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide only the final answer. No preamble, no explanation, no extra text. "
        "If the answer is a list, use comma-separated values."
    )
    fallback_reply = env.small(fallback_prompt, temperature=0.0)
    
    return clean_answer(fallback_reply)


def improve(source, report, env):
    """Analyze failures and generate a more robust version."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    if not wrong:
        return source

    cases = ""
    for r in wrong:
        cases += f"\n- Task: {r['task']}\n  Expected: {r['expected']}\n  Got: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer. Your goal is to improve the 'solve' function of an agent.\n"
        "The agent uses a small model to write Python code to solve tasks.\n\n"
        "CURRENT FAILURES:\n" + cases + "\n"
        "ANALYSIS OF FAILURES:\n"
        "1. Empty Output: The code ran but printed nothing, or the model failed to generate code.\n"
        "2. Formatting: The model's output (or the code's output) doesn't match the expected string format (e.g., list vs comma-separated).\n"
        "3. Logic: The code provided by the small model was logically incorrect for the specific math/logic problem.\n\n"
        "IMPROVEMENT DIRECTIONS:\n"
        "- Improve `clean_answer` to be more aggressive in stripping formatting artifacts.\n"
        "- Improve the `solve` prompt to provide better examples or constraints to the small model.\n"
        "- Ensure the fallback mechanism is robust.\n"
        "- Consider adding a 'verification' step or a more descriptive error message passed back to the model in the retry loop.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "Return the complete improved Python file in one ```python code block."
    )
    
    improved_code = env.big(prompt)
    extracted = extract_code(improved_code)
    return extracted if extracted else improved_code

