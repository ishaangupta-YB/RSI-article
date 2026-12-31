
"""Version 4. Enhanced reasoning, robust code generation, and improved fallback."""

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
    
    # Strategy 1: Semantic/Logic Check
    # If the task is a simple linguistic question, we might try direct reasoning first, 
    # but for many "logic" tasks, Python is much safer.
    semantic_indicators = ["who is", "what is", "relationship", "spell", "reverse", "how many sisters", "how many brothers"]
    is_semantic = any(ind in task.lower() for ind in semantic_indicators)
    
    # Strategy 2: Python Code Generation
    # We use a highly structured prompt to ensure the model uses Python for math, counting, and logic.
    code_prompt = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. Analyze the task. If it involves math, counting, probability, base conversion, ciphers, or complex logic, use Python.\n"
        "2. Write a complete Python script to solve it.\n"
        "3. For probability (dice/coins), use exact counting or itertools.combinations/permutations; avoid random simulation unless necessary.\n"
        "4. For base conversion, implement a function that handles any base.\n"
        "5. For ciphers, implement the decryption logic (e.g., Caesar shift).\n"
        "6. For counting (legs/animals), use a dictionary or list of tuples for precision.\n"
        "7. For bitwise operations, ensure you handle signed integers correctly.\n"
        "8. The script MUST print ONLY the final answer as the last line (e.g., print(result)).\n"
        "9. If the answer is a fraction, print it as 'numerator/denominator'.\n"
        "10. Return ONLY the python code inside a code block."
    )
    
    # We attempt Python for almost everything except very simple semantic questions.
    # Even "reverse this word" is safer in Python.
    if not is_semantic or any(word in task.lower() for word in ["count", "math", "base", "cipher", "probability", "dice", "binary", "swaps", "legs", "bit", "hex"]):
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
                if ans and ans.lower() not in ["error", "none", "nan", ""]:
                    # Clean up common extra quotes or newlines
                    ans = ans.strip('"').strip("'").strip()
                    return ans
            
            # If code failed, update prompt with the error
            code_prompt = (
                f"The previous Python code failed. Fix it.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Return ONLY the fixed python code block."
            )

    # Strategy 3: Fallback to Direct Reasoning (for semantics or if Python fails)
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as a single word, a simple value, or the exact requested string. "
        "Do not include any explanations, conversational filler, or extra text. "
        "Just the answer."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Post-processing: if the model gave a sentence, try to extract the core answer
    if len(fallback_ans.split()) > 10:
        fallback_ans = env.small(f"Extract only the final answer from this text: '{fallback_ans}'", temperature=0.0)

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
        "- Probability (Dice/Coins): Small model failed to calculate exact fractions or used wrong math.\n"
        "- Counting (Legs/Animals): Logic error in counting or missed specific animal leg counts.\n"
        "- Bitwise/Hex: Handling of signed integers or bit-depth was incorrect.\n"
        "- Base Conversion: Failed to convert correctly.\n"
        "- Ciphers: Failed to identify or implement decryption.\n"
        "- Logic/Semantic: Returned the wrong part of the relationship or incorrect word order.\n"
        "- Binary Swaps: Incorrect algorithmic approach.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Refine the Python prompt to demand specific techniques: itertools for probability, explicit base-conversion loops, and bitwise-safe logic.\n"
        "2. Ensure the fallback mechanism is extremely aggressive in stripping extra text.\n"
        "3. Make sure the extraction of code is robust.\n"
        "4. For math/probability, emphasize using exact integer math and then converting to a fraction if needed.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
