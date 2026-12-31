
"""Version 4. Improved solve() with robust Python execution and better task handling."""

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
    
    # 1. Heuristic to decide if we should favor Python or Small Model
    # Tasks involving math, counting, logic, ciphers, or string manipulation are better in Python.
    python_keywords = [
        "dice", "probability", "odds", "how many", "legs", "swaps", "binary", 
        "cipher", "decrypt", "reverse", "spell", "math", "calculate", "sum",
        "total", "probability", "fraction", "alternating", "swaps", "switched"
    ]
    use_python = any(kw in task.lower() for kw in python_keywords)

    # 2. Python-based solving strategy
    if use_python:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this task precisely.\n"
            "2. For probability/dice: Use itertools.product to find all combinations or use math.comb.\n"
            "3. For counting legs/animals: Create a dictionary with leg counts (e.g., {'giraffe': 4, 'jellyfish': 0, ...}) and sum them.\n"
            "4. For ciphers: Implement the shift logic. Try all 26 shifts if the shift is unknown.\n"
            "5. For string reversal/spelling: Use slicing [::-1].\n"
            "6. For binary/alternating: Calculate the number of swaps needed to reach '0101...' or '1010...'.\n"
            "7. For family logic: Define the relationships clearly in code.\n"
            "8. IMPORTANT: The script MUST print ONLY the final answer as its last line. No extra text.\n"
            "9. If the answer is a fraction, print it as 'numerator/denominator'.\n"
            "10. If the answer is a decimal, print it as a number (e.g., 0.9375).\n"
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
                    # Clean up common extra quotes or newlines
                    ans = ans.strip('"').strip("'").strip()
                    # Check if it's a fraction or decimal as requested
                    return ans
            
            # If code failed, update prompt with the error
            error_msg = result['stderr'] if result['stderr'] else result['stdout']
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {error_msg}\n"
                f"Please rewrite the Python script to fix this. Ensure the final print() contains only the answer. "
                f"Return ONLY the code block."
            )

    # 3. Fallback to Direct Reasoning (for semantic/linguistic tasks or if Python fails)
    # This is used for "How is X related to Y?" or "Who is..."
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanations. No conversational filler. "
        "If it's a relationship, provide one word. If it's a name, just the name. "
        "If it's a list, provide the list as requested."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Post-process fallback answer
    # If the model is still too chatty, try one last extraction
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
        "- Dice/Probability: Failed to calculate the exact fraction/combinations.\n"
        "- Caesar Cipher: Failed to decrypt correctly.\n"
        "- Counting Legs: Failed to account for all animals (e.g., jellyfish have 0, lobsters have 10).\n"
        "- Family Logic: Incorrectly identified relationship.\n"
        "- Binary Swaps: Failed the algorithmic calculation.\n"
        "- String Reversal: Failed to reverse the list or word.\n"
        "- Sister/Brother: Logic error in family tree counting.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Refine the Python prompt to be extremely specific about common task types (dice, counting, ciphers).\n"
        "2. For 'counting' tasks, explicitly tell the model to use a dictionary of animal leg counts.\n"
        "3. For 'probability' tasks, explicitly tell the model to use itertools.product or math.comb to find exact counts.\n"
        "4. For 'cipher' tasks, tell the model to iterate through all 26 possible shifts.\n"
        "5. For 'binary' tasks, provide a hint about the two possible alternating patterns (0101... and 1010...).\n"
        "6. Ensure the extraction logic is robust.\n"
        "7. Improve the fallback mechanism for semantic questions.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
