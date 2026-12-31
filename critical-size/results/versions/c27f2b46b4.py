
"""Version 4. Improved solve() with robust task routing, specialized Python prompts, and better fallback."""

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
    
    # Identify if the task is primarily a coding/calculation task
    # This helps avoid the "semantic" trap for tasks that actually need math/logic.
    coding_indicators = [
        "convert", "base", "probability", "odds", "dice", "probability",
        "how many legs", "count", "cipher", "decrypt", "caesar", "binary",
        "swaps", "alternating", "hexadecimal", "math", "calculate", "stock",
        "reverse", "backward", "spell", "fraction", "bit", "integer"
    ]
    
    is_coding_task = any(ind in task_lower for ind in coding_indicators)

    # Strategy 1: Python Code Generation
    if is_coding_task:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Analyze the task. If it involves math, logic, counting, base conversion, or ciphers, use Python.\n"
            "2. For probability, use exact math (fractions) or exhaustive enumeration (itertools).\n"
            "3. For base conversion, use `int(val, base)` for input and a custom function for output if target base > 10.\n"
            "4. For ciphers, implement the shift logic precisely.\n"
            "5. For counting (e.g., legs), use a dictionary to map animals to leg counts.\n"
            "6. For bitwise operations, use Python's integer handling and handle signedness if necessary.\n"
            "7. The script MUST print ONLY the final answer as the last line.\n"
            "8. If the answer is a fraction, print as 'numerator/denominator'.\n"
            "9. If the answer is a hex value, include the '0x' prefix if requested.\n"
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
                if ans:
                    # Clean up common extra quotes or newlines
                    ans = ans.strip('"').strip("'").strip()
                    # If the answer is a number but the task asks for a string (like a name), 
                    # we might need to be careful, but usually, the code handles it.
                    return ans
            
            # If code failed, update prompt
            error_msg = result['stderr'] if result['stderr'] else result['stdout']
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {error_msg}\n"
                f"Please rewrite the Python script to fix this. Return ONLY the code block."
            )

    # Strategy 2: Direct Reasoning (Fallback for semantic/logic/linguistic tasks)
    # If the task is clearly semantic (e.g., "What relation is...") or if Python failed.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as a single word, a simple value, or the exact requested string. "
        "Do not include any explanations, conversational filler, or extra text. "
        "Just the answer. If it's a relationship, provide only the relationship name."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Clean up the fallback answer
    # If the model provides a long sentence, try to extract the core answer.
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
        "- Base conversion: The model failed to convert correctly.\n"
        "- Probability: The model failed to calculate combinations or used simulation instead of exact math.\n"
        "- Counting legs: The model didn't use Python for counting.\n"
        "- String manipulation: Failed simple tasks like reversing or spelling.\n"
        "- Logic/Semantic: Provided sentences instead of single words (e.g., 'Margaret is married to Grace').\n"
        "- Bitwise: Failed hex/signed integer math.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Refine the 'is_coding_task' detection to be more aggressive.\n"
        "2. Improve the Python prompt to demand exact math for probability and specific logic for ciphers/bases.\n"
        "3. Ensure the fallback (Direct Reasoning) is used for relationship/semantic tasks and is strictly concise.\n"
        "4. Add logic to handle common formatting issues (stripping $, units, etc. if they aren't part of the expected answer).\n"
        "5. For probability, explicitly suggest using `fractions.Fraction` or `itertools.product` for exactness.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
