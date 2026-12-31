
"""Version 4. Enhanced solve() with robust classification, specialized Python prompting, and better error recovery."""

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
    """Answer one task using a multi-strategy approach with improved logic detection."""
    
    task_lower = task.lower()
    
    # 1. Identify if the task is better suited for Python or direct reasoning.
    # Math, counting, base conversion, ciphers, complex logic, and probability are Python-heavy.
    python_keywords = [
        "binary", "base", "convert", "probability", "dice", "odds", "fraction", 
        "swaps", "alternating", "cipher", "decrypt", "count", "how many", 
        "legs", "math", "calculate", "sum", "total", "hexadecimal", "0x", 
        "probability", "itertools", "combinations", "permutation", "bit", "bits"
    ]
    
    # Semantic/Linguistic tasks that might be better as direct reasoning if they are simple.
    # However, if they involve "reverse" or "spell", Python is safer.
    is_python_task = any(kw in task_lower for kw in python_keywords)
    if "reverse" in task_lower or "spell" in task_lower:
        is_python_task = True

    # 2. Python Strategy
    if is_python_task:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a complete, robust Python script to solve this task.\n"
            "2. Use 'itertools' for combinations/permutations if needed.\n"
            "3. For base conversion, use int(val, base) and custom logic for target bases.\n"
            "4. For Caesar ciphers, iterate through all 26 possible shifts.\n"
            "5. For math/probability, use exact integer math or fractions if possible, or simulation if necessary.\n"
            "6. For bitwise/hex tasks, handle signedness carefully (e.g., if negative, return '-0x...').\n"
            "7. The script MUST print ONLY the final answer as the very last line. No extra text.\n"
            "8. If the answer is a fraction, print as 'numerator/denominator'.\n"
            "9. Ensure the output is cleaned of any extra quotes or spaces.\n"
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
                if ans:
                    # Clean common artifacts
                    ans = ans.strip('"').strip("'").strip()
                    # If the answer is a single word or number, return it.
                    # If it's a long sentence, we might have failed.
                    if len(ans.split()) < 10:
                        return ans
            
            # Feedback loop for failed Python attempts
            error_msg = result['stderr'] if result['stderr'] else result['stdout']
            code_prompt = (
                f"The previous Python code failed or produced an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {error_msg}\n"
                f"Please rewrite the Python script. Be more careful with the logic. "
                f"Return ONLY the code block."
            )

    # 3. Fallback Strategy: Direct Reasoning (Semantic/Simple Logic)
    # This is used if is_python_task was False OR if all Python attempts failed.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide ONLY the final answer. No explanations, no preamble, no 'The answer is...'. "
        "If it's a name, a number, a word, or a relationship, provide just that."
    )
    
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Final cleaning of fallback answer
    fallback_ans = fallback_ans.strip().strip('"').strip("'")
    
    # If the model gave a sentence, try to extract the last part/core answer
    if len(fallback_ans.split()) > 10:
        fallback_ans = env.small(f"Extract the core answer from this: '{fallback_ans}'. Return only the answer.", temperature=0.0)
        fallback_ans = fallback_ans.strip().strip('"').strip("'")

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
        "- Binary swaps: Python logic was likely incorrect (need to count mismatches for two possible patterns).\n"
        "- Bit counting: Python code might not have been generated or was incorrect.\n"
        "- Matilda logic: This is a complex relationship/set problem. Python is better for this.\n"
        "- Spelling/Reverse: The fallback was used instead of Python, or the fallback was poor.\n"
        "- Electrician math: Simple arithmetic, but likely failed due to incorrect logic or fallback.\n"
        "- Hex/Signed: The code didn't handle negative hex correctly.\n"
        "- List reversal: The model failed to use Python for a simple string/list task.\n"
        "- Caesar cipher: The model failed to use Python to brute-force the shift.\n"
        "- Base conversion: The model didn't use Python correctly.\n"
        "- Probability/Dice: The model didn't use combinations/itertools.\n"
        "- Counting legs: The model failed to use Python for counting.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Broaden 'is_python_task' detection to include 'reverse', 'spell', 'list', 'reorder', 'relationship'.\n"
        "2. Refine the Python prompt to be extremely explicit about handling specific math/logic types.\n"
        "3. Ensure Python code handles negative hex results correctly (e.g., manual string formatting).\n"
        "4. Improve the fallback extraction to be more aggressive in stripping filler.\n"
        "5. Make sure the code prompt for Python explicitly mentions 'itertools' and 'math' modules.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
