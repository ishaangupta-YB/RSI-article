
"""Version 4. Improved task classification, robust Python generation, and strict output cleaning."""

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
    
    # 1. Heuristic-based classification
    task_lower = task.lower()
    is_math_or_logic = any(kw in task_lower for kw in [
        "how many", "probability", "odds", "dice", "sum", "total", "calculate", 
        "convert", "base", "hexadecimal", "cipher", "decrypt", "math", "probability",
        "probability", "fraction", "percentage", "probability"
    ])
    is_string_manip = any(kw in task_lower for kw in ["reverse", "spell", "backward", "list of words"])
    is_semantic = any(kw in task_lower for kw in ["who is", "what relation", "relationship", "how many sisters", "how many brothers"])

    # 2. Python Strategy
    # We favor Python for anything that requires calculation, counting, or complex transformations.
    if is_math_or_logic or is_string_manip:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve the task.\n"
            "2. For math/counting: Use exact arithmetic or itertools. For probability, calculate the exact fraction or decimal.\n"
            "3. For base conversion: Use int(val, base) for input and a custom function for output if needed.\n"
            "4. For ciphers: Implement the shift/mapping logic explicitly.\n"
            "5. For string reversal/lists: Use slicing [::-1] or list methods.\n"
            "6. IMPORTANT: The script MUST print ONLY the final answer as the last line. No explanations.\n"
            "7. If the answer is a fraction like 39/140, print '39/140'.\n"
            "8. If the answer is hex like 0x32758, print '0x32758'.\n"
            "Return ONLY the python code inside a code block."
        )
        
        for attempt in range(3):
            code_reply = env.small(code_prompt, temperature=0.0)
            
            # Extraction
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
                # Clean up common artifacts
                ans = ans.strip('"').strip("'").strip()
                if ans:
                    return ans
            
            # Update prompt with error for next attempt
            error_msg = result['stderr'] if result['stderr'] else result['stdout']
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {error_msg}\n"
                f"Please rewrite the Python script to be more robust. Return ONLY the code block."
            )

    # 3. Fallback Strategy (Semantic or if Python fails)
    # For semantic tasks, we want a very direct answer.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as a single word, a simple value, or the exact requested string. "
        "Do not include any explanations, conversational filler, or extra text. "
        "If the answer is a relationship, provide only the relationship (e.g., 'son')."
        "Just the answer."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Post-processing for the fallback answer
    fallback_ans = fallback_ans.strip().strip('"').strip("'")
    
    # If the fallback answer is too long, it's likely the model failed to be concise.
    if len(fallback_ans.split()) > 10:
        fallback_ans = env.small(f"Extract only the core answer from this text: '{fallback_ans}'. Return nothing else.", temperature=0.0).strip()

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
        + "\n\nANALYSIS:\n"
        "1. Counting Legs: The model failed to use Python for the calculation. The prompt must force Python for counting/math.\n"
        "2. Hexadecimal/Bits: The model missed the '0x' prefix or failed the bitwise logic. Prompt must emphasize format.\n"
        "3. Caesar Cipher: The model failed to generate code for the decryption. Prompt must emphasize cipher logic.\n"
        "4. Semantic/Relationship: The model gave a sentence instead of a single word. Fallback must be stricter.\n"
        "5. Dice/Probability: The model likely guessed or used wrong logic. Python is required.\n"
        "6. String Reversal: The model failed to handle the specific string or list. Python is required.\n"
        "7. Base Conversion: The model failed the conversion. Python is required.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Refine the 'is_math_or_logic' and 'is_string_manip' detection.\n"
        "- Make the Python prompt much more explicit about formats (0x, fractions, etc.).\n"
        "- Ensure the fallback mechanism is extremely aggressive in stripping text.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
