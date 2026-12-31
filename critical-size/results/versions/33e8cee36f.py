
"""Version 4. Enhanced multi-strategy agent with robust task routing and error recovery."""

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
    
    # Classification
    is_math_or_logic = any(kw in task_lower for kw in [
        "probability", "dice", "odds", "fraction", "how many", "calculate", 
        "math", "sum", "total", "swaps", "minimum", "maximum", "bits", 
        "hexadecimal", "0x", "binary", "square meters", "harvest"
    ])
    is_cipher = any(kw in task_lower for kw in ["cipher", "decrypt", "decode", "caesar"])
    is_string_manip = any(kw in task_lower for kw in ["reverse", "spell", "backward", "string"])
    is_semantic = any(kw in task_lower for kw in ["relationship", "who is", "how is", "is married to"])

    # Strategy 1: Python-based solving (Primary for Math, Logic, Ciphers, Strings, Counting)
    # We use Python for almost everything except pure semantic/linguistic questions.
    if not is_semantic or is_math_or_logic or is_cipher or is_string_manip:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve the task precisely.\n"
            "2. For math/probability: Use exact calculations (fractions, combinations) or exhaustive simulation.\n"
            "3. For hex/bit manipulation: Use integer arithmetic. Handle signedness if mentioned.\n"
            "4. For ciphers: Implement the shift/substitution logic.\n"
            "5. For string manipulation: Use Python string methods (e.g., [::-1]).\n"
            "6. For counting: Define a dictionary or list of animal/object counts and sum them.\n"
            "7. For logic/family trees: Model the relationships explicitly.\n"
            "8. IMPORTANT: The script MUST print ONLY the final answer as its last line.\n"
            "9. If the answer is a fraction, print as 'numerator/denominator'.\n"
            "10. If the answer is a hex value, print it with the '0x' prefix.\n"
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
                # Try to strip potential markdown if extraction failed
                code = code_reply.replace("```python", "").replace("```", "").strip()
                if not code: continue

            result = env.python(code)
            
            if not result["stderr"]:
                ans = result["stdout"].strip()
                if ans:
                    # Clean up common extra quotes or newlines
                    ans = ans.strip('"').strip("'").strip()
                    # Check if it's a single word/number
                    return ans
            
            # If code failed, update prompt with the error
            error_msg = result['stderr'] if result['stderr'] else result['stdout']
            code_prompt = (
                f"The previous Python code failed or produced incorrect output.\n"
                f"Task: {task}\n"
                f"Error/Output: {error_msg}\n"
                f"Please rewrite the Python script to fix this. Ensure you handle all edge cases. "
                f"Return ONLY the code block."
            )

    # Strategy 2: Fallback to Direct Reasoning (for semantics or if Python fails)
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanation. "
        "If it's a relationship, provide one word. "
        "If it's a number, provide just the number. "
        "If it's a string, provide the exact string."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Final cleaning
    fallback_ans = fallback_ans.strip().strip('"').strip("'")
    if len(fallback_ans.split()) > 12:
        # If the model is being wordy, ask for a summary
        fallback_ans = env.small(f"Extract only the core answer from this: '{fallback_ans}'", temperature=0.0).strip()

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
        "- Caesar Cipher: The code failed to decrypt or the prompt didn't force code.\n"
        "- Bitwise/Hex: The model didn't use Python's bitwise operators correctly or didn't handle signedness.\n"
        "- Logic (Matilda/Colleagues): The model failed to model the set of people correctly.\n"
        "- Probability: The model likely used floats instead of exact fractions.\n"
        "- String/Reverse: The model didn't use Python to ensure accuracy.\n"
        "- Counting: The model likely hallucinated numbers instead of using a script.\n\n"
        "IMPROVEMENT STRATEGIES:\n"
        "1. Increase the 'aggression' of using Python. If a task has any numbers, logic, or patterns, use Python.\n"
        "2. Improve the Python prompt to demand exactness (e.g., 'use fractions module for probability', 'use bitwise operators for hex').\n"
        "3. Add a 'cleaning' step for the Python output to remove any accidental text.\n"
        "4. Refine the semantic fallback to be more strict.\n"
        "5. Ensure the extraction logic is extremely robust to various markdown styles.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
