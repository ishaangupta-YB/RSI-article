
"""Version 4. Improved solve() with robust task classification, specific Python prompts, and improved fallback."""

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
    
    # Task Classification
    is_math = any(x in task_lower for x in ["probability", "dice", "odds", "math", "calculate", "sum", "total", "how many", "how much", "fraction", "probability"])
    is_code_task = any(x in task_lower for x in ["convert", "base", "cipher", "decrypt", "reverse", "spell", "swap", "binary", "hex", "0x"])
    is_logic = any(x in task_lower for x in ["relationship", "brother", "sister", "family", "married", "son", "daughter"])
    is_semantic = any(x in task_lower for x in ["who is", "what is", "describe"])

    # Strategy 1: Python-based solving for complex tasks
    # We use Python for math, base conversion, ciphers, counting, and logic problems.
    if is_math or is_code_task or "count" in task_lower or "list" in task_lower:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this task precisely.\n"
            "2. For math/probability: Use exact calculations (fractions if needed) or exhaustive enumeration. Avoid float precision issues if possible.\n"
            "3. For base conversion: Use `int(val, base)` for input and a custom function for output.\n"
            "4. For ciphers: Brute force the shift (0-25) and check for English-like words or the specific context.\n"
            "5. For counting legs/items: Use a dictionary to map animal names to leg counts.\n"
            "6. For binary swaps: Use a greedy or exhaustive approach to find the minimum swaps.\n"
            "7. For family logic: Model the relationships as a graph or via explicit objects.\n"
            "8. For word reversal/spelling: Use string slicing `[::-1]`.\n"
            "9. IMPORTANT: The script MUST print ONLY the final answer as its last line. No extra text.\n"
            "10. If the answer is a fraction, print 'numerator/denominator'.\n"
            "Return ONLY the python code inside a code block."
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
                continue

            result = env.python(code)
            
            if not result["stderr"]:
                ans = result["stdout"].strip()
                # Clean common artifacts
                ans = ans.strip('"').strip("'").strip()
                if ans:
                    return ans
            
            # Update prompt on failure
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script. Ensure it handles all edge cases and prints ONLY the final answer. Return ONLY the code block."
            )

    # Strategy 2: Fallback to Direct Reasoning (for simple semantics or if Python fails)
    # We use this for simple "who is" or "what is" if they aren't clearly logic/math.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer ONLY. No explanations, no conversational filler. "
        "If it's a relationship, provide just the word (e.g., 'son'). "
        "If it's a number, provide just the number. "
        "If it's a string, provide just the string."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Post-process fallback
    fallback_ans = fallback_ans.strip().strip('"').strip("'")
    if len(fallback_ans.split()) > 10:
        # Try to extract the answer if the model was too wordy
        fallback_ans = env.small(f"Extract the core answer from this: '{fallback_ans}'. Return only the answer.", temperature=0.0).strip()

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
        "- Counting legs: The model failed to use a dictionary/loop logic in Python.\n"
        "- Pizza math: The model didn't multiply by 7 (days in a week).\n"
        "- Binary swap: The model failed to implement the correct algorithm for minimum swaps.\n"
        "- Base conversion: The model likely confused the input and output.\n"
        "- Probability: The model used floats instead of exact fractions or combinations.\n"
        "- Caesar Cipher: The model failed to find the shift or the code didn't run.\n"
        "- Family logic: The model failed to trace the relationships (e.g., Sarah's brother's sisters).\n"
        "- Word reversal: The model failed simple string operations.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Make the Python prompt even more explicit about using 'itertools' for combinations/permutations and 'collections' for counting.\n"
        "2. Ensure the Python prompt explicitly commands the use of 'int(x, base)' for conversions and 'format' or custom logic for base > 10.\n"
        "3. For Caesar Cipher, suggest a brute-force approach in the Python prompt.\n"
        "4. For family logic, suggest modeling the family tree.\n"
        "5. Ensure the fallback 'Direct Reasoning' is extremely strict about 'ONLY the answer'.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
