
"""Version 4. Improved solve() with robust task classification, enhanced Python prompting, and specialized handling."""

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
    
    # Strategy 1: Python-first for computational/logic tasks
    # We expand the list of triggers for Python to catch more complex reasoning.
    python_triggers = [
        "dice", "probability", "odds", "fraction", "binary", "base", "hex", 
        "cipher", "decrypt", "reverse", "spell", "count", "how many", 
        "math", "calculate", "swaps", "alternating", "legs", "animals", 
        "bit", "integer", "0x", "list", "word", "sisters", "brothers", "family"
    ]
    
    is_python_task = any(trigger in task_lower for trigger in python_triggers)

    code_prompt = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. Write a Python script to solve this task precisely.\n"
        "2. For math/probability: Use exact integer arithmetic or the `fractions` module for probabilities. "
        "If a fraction is required, print it as 'numerator/denominator'.\n"
        "3. For bitwise/hex: Use hex() and handle signedness correctly (e.g., if result is negative, print '-0x...').\n"
        "4. For ciphers: Implement the shift/mapping logic.\n"
        "5. For counting/logic: Use loops, lists, or dictionaries to be 100% accurate.\n"
        "6. For string manipulation: Use Python's slicing or string methods.\n"
        "7. For family/logic: Model the relationships clearly.\n"
        "8. The script MUST print ONLY the final answer as the last line.\n"
        "9. Do not print any other text, debugging info, or explanations.\n"
        "Return ONLY the python code inside a code block."
    )
    
    if is_python_task:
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
                continue

            result = env.python(code)
            
            if not result["stderr"]:
                ans = result["stdout"].strip()
                if ans:
                    # Clean up common extra quotes or newlines
                    ans = ans.strip('"').strip("'").strip()
                    # Special check: if the answer looks like a float but was requested as a fraction
                    # we can't easily fix it here, but the prompt asks for fractions.
                    return ans
            
            # If code failed, update prompt with the error
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script to fix this. Return ONLY the code block."
            )

    # Strategy 2: Fallback to Direct Reasoning (for semantic/linguistic tasks or if Python fails)
    # This is used for tasks like "How is Lucy related to Joseph?"
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as a single word, a simple value, or the exact requested string. "
        "Do not include any explanations, conversational filler, or extra text. "
        "Just the answer. If the answer is a relationship, provide only the relationship word."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Post-processing fallback
    fallback_ans = fallback_ans.strip().strip('"').strip("'")
    
    # If the model provides a long sentence, try to extract the core answer.
    if len(fallback_ans.split()) > 10:
        fallback_ans = env.small(f"Extract only the final answer from this text: '{fallback_ans}'", temperature=0.0).strip().strip('"').strip("'")

    return fallback_ans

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
        "- Dice/Prob: Need exact fractions (use `fractions.Fraction`).\n"
        "- Binary/Hex: Need careful signed integer handling.\n"
        "- Logic/Family: Python is better for simulating relationships or counting.\n"
        "- String/Spelling: Python is much more reliable than the small model.\n"
        "- Counting: Use explicit logic/loops in Python.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Increase the sensitivity of `is_python_task` to catch more logic/counting/string tasks.\n"
        "2. Refine the Python prompt to explicitly mention `fractions.Fraction` for probability and specific handling for signed hex.\n"
        "3. Ensure the fallback reasoning prompt is extremely strict about brevity.\n"
        "4. Improve code extraction to be more robust.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
