
"""Version 4. Robust multi-strategy solver with improved task routing and error recovery."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]

def solve(task, env):
    """Answer one task using a multi-strategy approach."""
    
    task_lower = task.lower()
    
    # Detect if the task is likely to require Python code
    # We include a wider range of triggers for Python-based solving
    code_triggers = [
        "probability", "odds", "dice", "coin", "math", "calculate", "sum", "total",
        "base", "convert", "binary", "hex", "octal", "cipher", "decrypt", "caesar",
        "swap", "minimum number", "swaps", "alternating", "string", "reverse", 
        "spell", "backward", "how many", "legs", "count", "list", "combinations",
        "itertools", "0x", "<<", ">>"
    ]
    
    is_likely_code = any(trigger in task_lower for trigger in code_triggers)
    
    # Strategy 1: Python-based solving
    if is_likely_code:
        # We construct a prompt that forces the model to think about the logic first
        # and provides specific guidance for common failure modes.
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Analyze the task requirements (math, logic, string manipulation, or conversion).\n"
            "2. Write a Python script to solve it using the standard library.\n"
            "3. For probability/dice: Use exact calculations (e.g., math.comb) or exhaustive iteration, NOT simulation.\n"
            "4. For base conversion: Use int(val, base) for input and a custom function for output.\n"
            "5. For ciphers: Iterate through all possible shifts (0-25) and check for English-like text if needed.\n"
            "6. For counting: Explicitly define a dictionary of attributes (e.g., legs per animal) and sum them.\n"
            "7. For string tasks: Use Python's slicing/methods (e.g., [::-1]).\n"
            "8. The script MUST print ONLY the final answer as its last line.\n"
            "9. If the answer is a fraction, print it as 'numerator/denominator'.\n"
            "10. If the answer is a hex value, include the '0x' prefix if the task implies it.\n"
            "Return ONLY the python code inside a ```python code block."
        )

        for attempt in range(3):
            code_reply = env.small(code_prompt, temperature=0.0)
            
            # Extraction logic
            code = ""
            if "```python" in code_reply:
                code = code_reply.split("```python")[1].split("```")[0].strip()
            elif "```" in code_reply:
                code = code_reply.split("```")[1].split("```")[0].strip()
            else:
                code = code_reply.strip()
                
            if not code:
                # If code extraction fails, try a direct fallback for this attempt
                break

            result = env.python(code)
            
            if not result["stderr"]:
                ans = result["stdout"].strip()
                if ans:
                    # Clean up common extra quotes or newlines
                    ans = ans.strip('"').strip("'").strip()
                    # Check if the answer is a number but the task expects a string/word
                    # In this environment, we usually return what the code gives.
                    return ans
            
            # Update prompt for the next attempt with error feedback
            error_msg = result['stderr'] if result['stderr'] else result['stdout']
            code_prompt = (
                f"The previous Python code failed or produced the wrong result.\n"
                f"Task: {task}\n"
                f"Error/Output: {error_msg}\n"
                f"Please rewrite the Python script to be more robust. Return ONLY the code block."
            )

    # Strategy 2: Direct Semantic/Logic Check (Fallback)
    # Used for purely linguistic tasks or if Python fails.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanation, no preamble, no conversational filler.\n"
        "If the answer is a single word, provide just that word.\n"
        "If the answer is a number, provide just the number.\n"
        "If the answer is a relationship, provide just the relationship word."
    )
    
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Final cleanup: if the model gave a sentence, try to extract the essence
    if len(fallback_ans.split()) > 10:
        fallback_ans = env.small(f"Extract the single most important answer from this text: '{fallback_ans}'", temperature=0.0)

    return fallback_ans.strip().strip('"').strip("'")

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The goal is to maximize the score on various tasks including math, logic, and semantics.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nANALYSIS OF FAILURES:\n"
        "- Probability: The model used simulation (0.5) instead of exact calculation (0.9407...). Use math.comb.\n"
        "- String manipulation: Failed to reverse 'unpickable' or the word list. Use [::-1].\n"
        "- Counting: Failed to correctly map animal legs. Use a dictionary and a loop.\n"
        "- Base Conversion: Incorrectly converted base-6 to base-13. Use int(s, 6) then custom base conversion.\n"
        "- Logic/Relationships: Misidentified relationship (spouse vs father). Use careful reasoning.\n"
        "- Family logic: Miscounted sisters. Analyze the family tree carefully.\n"
        "- Hex: Missing '0x' prefix in some cases.\n"
        "- Caesar: Failed to decrypt. Use a loop through all 26 shifts.\n"
        "- Swaps: Failed the binary string swap problem. Use a correct algorithm.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Refine the Python prompt to demand exact math (math.comb) and specific algorithms.\n"
        "2. Improve the 'is_likely_code' heuristic to catch more mathematical/logical tasks.\n"
        "3. Ensure the fallback (semantic) mode is extremely aggressive in stripping extra text.\n"
        "4. Add a specific instruction in the code prompt to handle '0x' and base conversions correctly.\n"
        "5. Make sure the extraction of the code block is robust.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
