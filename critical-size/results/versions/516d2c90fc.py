
"""Version 4. Improved solve() with enhanced output cleaning, robust code execution, and multi-stage logic verification."""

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
    Aggressively cleans the output to match expected formats.
    Handles conversational filler, list representations, and numeric formats.
    """
    if not text:
        return ""
    
    # Remove conversational filler like "The answer is..." or "Winter is related to Robert."
    # We look for common patterns where the answer might be at the end.
    text = text.strip()
    
    # If the text contains a sentence-like structure, try to extract the core part.
    # This is a heuristic: if there's a period, maybe the answer is the last word/phrase.
    if "." in text and len(text.split()) > 3:
        # Try to find the last segment after a period or common connectors
        parts = re.split(r'\. | is |: ', text)
        if len(parts) > 1:
            text = parts[-1].strip()

    # Remove quotes and brackets
    text = text.strip().strip("'").strip('"').strip("[]").strip("()")
    
    # Handle Python list/tuple representations like ['a', 'b'] or ('a', 'b')
    if (text.startswith('[') and text.endswith(']')) or (text.startswith('(') and text.endswith(')')):
        try:
            lst = ast.literal_eval(text)
            if isinstance(lst, (list, tuple)):
                return ", ".join(map(str, lst))
        except:
            pass

    # Handle comma-separated lists that might have extra whitespace
    if "," in text:
        items = [i.strip() for i in text.split(",")]
        return ", ".join(items)

    return text

def solve(task, env):
    """
    Solves a task using a multi-stage approach: 
    1. Python code execution (for math/logic/coding).
    2. Direct extraction (for simple NLP).
    3. Refined fallback (for edge cases).
    """
    
    # STAGE 1: Python Code Generation
    # We instruct the model to be extremely careful about the output format.
    # We add specific instructions for math and word problems.
    prompt = (
        "Solve the following task by writing a Python code snippet.\n"
        "CRITICAL RULES:\n"
        "1. The code must be self-contained and use only the standard library.\n"
        "2. Use 'print()' to output ONLY the final answer.\n"
        "3. For math/counting tasks: calculate the exact number and print it.\n"
        "4. For word/logic tasks: print the specific single word or short phrase requested.\n"
        "5. Do not include units (e.g., print 218, not 218 minutes).\n"
        "6. If the answer is a list, print items separated by commas.\n\n"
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
            if len(reply.strip()) < 50:
                # If it's a very short reply, it might be a direct answer
                return clean_answer(reply)
            else:
                last_error = "No valid Python code block found."
                continue

        res = env.python(last_code)
        
        if res["stderr"] == "":
            stdout = res["stdout"].strip()
            if stdout:
                # Check if stdout is a number but task implies a different type? 
                # Usually, we just clean it.
                return clean_answer(stdout)
            else:
                last_error = "The script ran but produced no output (stdout was empty)."
        else:
            last_error = res["stderr"]

    # STAGE 2: Direct Answer (for when code is overkill or fails)
    # We use a very strict prompt to minimize conversational filler.
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide the answer and NOTHING ELSE. No explanations, no preamble, no sentences. "
        "Just the raw answer (e.g., a number, a single word, or a comma-separated list)."
    )
    fallback_reply = env.small(fallback_prompt, temperature=0.0)
    
    # Final cleaning attempt
    final_ans = clean_answer(fallback_reply)
    
    # If we still got something that looks like a sentence, try one more desperate clean
    if " " in final_ans and len(final_ans.split()) > 2:
        # Try to see if the last word is a number or a single word
        words = final_ans.split()
        if words[-1].isdigit():
            return words[-1]
        # If it's a single word answer, try to find it
        # This is a bit risky, but better than returning a sentence
        pass

    return final_ans


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])

    prompt = (
        "You are an expert developer improving an AI agent. "
        "The current agent is failing on several fronts:\n"
        "1. Empty Output: Sometimes code runs but returns nothing (e.g., the jellyfish task).\n"
        "2. Conversational Filler: It returns 'Winter is related to Robert.' instead of 'daughter'.\n"
        "3. Math/Logic errors: It fails on binary swap problems and complex time calculations.\n"
        "4. Formatting: It doesn't always strip units or handle list outputs correctly.\n\n"
        "IMPROVEMENT STRATEGIES:\n"
        "- Improve `clean_answer` to be more aggressive at stripping sentences and finding the 'core' answer.\n"
        "- Enhance `solve` prompt to explicitly forbid units and conversational filler.\n"
        "- In the Python execution loop, ensure we handle cases where the model might print something like 'The answer is 316'.\n"
        "- For math tasks, explicitly tell the model to use floating point if necessary but return integers if the answer is a whole number.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE CASES:\n" + cases + "\n\n"
        "Return the complete new file in one ```python code block."
    )
    
    improved_code = env.big(prompt)
    extracted = extract_code(improved_code)
    return extracted if extracted else improved_code
