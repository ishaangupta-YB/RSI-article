
"""Version 4. Enhanced reasoning, robust code generation, and better task classification."""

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
    is_math_or_logic = any(x in task_lower for x in ["probability", "dice", "how many", "math", "sum", "total", "legs", "odds", "fraction", "probability", "heads", "coin"])
    is_code_task = any(x in task_lower for x in ["base", "convert", "cipher", "decrypt", "reverse", "spell", "hexadecimal", "bit", "integer", "python", "list"])
    is_semantic = any(x in task_lower for x in ["relation", "who is", "what is", "relationship", "friend", "married"])

    # Strategy 1: Python-based solving (Primary for Math, Logic, Code, and complex Counting)
    # We use Python for almost everything that isn't a pure "Who is X" question.
    if is_math_or_logic or is_code_task or not is_semantic:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this task precisely.\n"
            "2. For MATH/PROBABILITY: Use exact calculations or itertools. Do not use random simulation unless necessary; prefer exhaustive counting.\n"
            "3. For BASE CONVERSION: Use int(val, base) for input and custom logic for output if needed.\n"
            "4. For CIPHERS: Implement the shift logic (e.g., Caesar). Check for common shifts.\n"
            "5. For STRING MANIPULATION (reverse/spell): Use slicing [::-1].\n"
            "6. For COUNTING (legs/people): Explicitly define the counts in a dictionary or list.\n"
            "7. For BITWISE/HEX: Use Python's hex() and bitwise operators. Handle signedness if requested.\n"
            "8. IMPORTANT: The script must print ONLY the final answer as its last line.\n"
            "9. If the answer is a fraction, print it as 'numerator/denominator'.\n"
            "10. If the answer is a decimal, print it exactly as needed.\n"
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
                code_prompt = f"Error: No code provided. Task: {task}. Return only python code."
                continue

            result = env.python(code)
            
            if not result["stderr"]:
                ans = result["stdout"].strip()
                if ans:
                    # Remove quotes and extra whitespace
                    ans = ans.strip('"').strip("'").strip()
                    # Check if it's a number that looks like a float but should be int
                    if ans.endswith('.0'):
                        try: ans = str(int(float(ans)))
                        except: pass
                    return ans
            
            # Update prompt for next attempt
            error_msg = result['stderr'] if result['stderr'] else result['stdout']
            code_prompt = (
                f"The previous Python code failed or gave the wrong answer.\n"
                f"Task: {task}\n"
                f"Error/Output: {error_msg}\n"
                f"Please rewrite the Python script to fix this. Return ONLY the code block."
            )

    # Strategy 2: Direct Reasoning (Fallback for semantic or if code fails)
    # This is used for "What is the relation..." or if Python attempts are exhausted.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanations, no filler, no conversational text. "
        "If the answer is a single word, provide only that word. If it's a value, provide only that value."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Final Cleanup
    # If the model gave a sentence, try to extract the core answer.
    if len(fallback_ans.split()) > 10:
        fallback_ans = env.small(f"Extract only the core answer from this text: '{fallback_ans}'. Respond with only the answer.", temperature=0.0)

    return fallback_ans.strip().strip('"').strip("'").strip('.')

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
        "- Probability: Often returns wrong values or fails to use exact combinations.\n"
        "- Logic/Semantic: Often returns a sentence instead of a single word (e.g., 'Charlotte is...').\n"
        "- Base/Hex: Failed to handle bitwise or conversion correctly.\n"
        "- String/Reverse: Failed simple string tasks.\n"
        "- Counting: Incorrectly counted legs or people.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Ensure the Python prompt is extremely explicit about math (use itertools, not random).\n"
        "2. For semantic tasks, if Python is used, it's often overkill; rely on a very strict 'Direct Answer' fallback.\n"
        "3. Improve the 'Direct Answer' prompt to forbid any conversational filler.\n"
        "4. Ensure the code extraction is robust.\n"
        "5. For hex/bitwise tasks, remind the model to handle signedness and bit depth.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
