
"""Version 4. Improved solve() with robust logic, better classification, and strict output formatting."""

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
    
    # 1. Classification
    task_lower = task.lower()
    
    # High confidence for Python-based tasks
    python_indicators = [
        "calculate", "probability", "odds", "how many", "count", "legs", 
        "convert", "base", "cipher", "decrypt", "swaps", "binary", 
        "dice", "percentage", "fraction", "reverse", "list of words",
        "math", "probability", "probability", "combinations"
    ]
    
    # If it looks like a math/logic/coding problem, prioritize Python
    use_python = any(ind in task_lower for ind in python_indicators)
    
    # 2. Python Strategy
    if use_python:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this task exactly.\n"
            "2. For probability/dice: Use itertools or exact counting, not simulation.\n"
            "3. For base conversion: Convert the input number to the target base.\n"
            "4. For Caesar cipher: Try all 26 shifts and find the one that looks like English.\n"
            "5. For counting/logic: Define all entities clearly (e.g., how many legs each animal has).\n"
            "6. For string manipulation: Use Pythonic methods (e.g., [::-1] for reverse).\n"
            "7. For fractions: Print as 'numerator/denominator'.\n"
            "8. For percentages: Print as the number (e.g., 20, not 20%).\n"
            "9. For lists: Follow the requested format (e.g., 'a, b, c').\n"
            "10. The script MUST print ONLY the final answer as its last line.\n"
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
                    # Clean up common artifacts
                    ans = ans.strip('"').strip("'").strip()
                    # Check if it's a decimal that should be an integer or a specific format
                    if ans.endswith('.0'):
                        ans = ans[:-2]
                    return ans
            
            # Feedback loop for code
            code_prompt = (
                f"The previous Python code failed or gave the wrong answer.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script. Ensure the logic is mathematically sound and the output format is exact. Return ONLY the code block."
            )

    # 3. Semantic/Direct Strategy (Fallback)
    # If Python didn't run or wasn't triggered, try the small model directly.
    # We use a very strict prompt to avoid conversational filler.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanations, no 'The answer is...', no punctuation unless part of the answer. "
        "If it's a relationship, give one word. If it's a list, follow the format. "
        "Just the answer."
    )
    
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Final cleanup for semantic answers
    # If the model is being chatty, try one last extraction
    if len(fallback_ans.split()) > 10:
        fallback_ans = env.small(f"Extract only the core answer from this: '{fallback_ans}'", temperature=0.0)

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
        "- Logic: 'William's brother' implies we need to track family members correctly.\n"
        "- String: 'salmagundi' reverse failed.\n"
        "- Counting: Animal legs (insects=6, woodlouse=14, etc.) were miscounted.\n"
        "- Base: 16 in base 13 is 13 (1*13 + 3). The model returned 10 (which is 16 in base 16).\n"
        "- Cipher: Caesar cipher shift was wrong.\n"
        "- Probability: Dice probability needs exact calculation (combinations), not simulation.\n"
        "- Formatting: Percentage '20.00%' vs '20', 'Margaret is...' vs 'daughter'.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Refine the Python prompt to explicitly handle math/logic nuances (e.g., 'exact counting', 'not simulation').\n"
        "2. Improve the 'is_semantic' vs 'is_python' heuristic.\n"
        "3. Ensure string cleaning handles trailing periods and extra quotes.\n"
        "4. Add specific instruction for base conversion: 'convert the input value to the target base'.\n"
        "5. For probabilities, tell the model to use 'itertools' and 'fractions' module for exactness.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
