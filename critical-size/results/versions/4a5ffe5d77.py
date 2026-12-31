
"""Version 4. Improved solve() with better task detection, robust Python generation, and precise cleaning."""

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
    
    # Detect if the task is likely a math, logic, or coding problem
    # Even semantic tasks like "reverse this list" are better solved with code.
    code_triggers = [
        "calculate", "probability", "dice", "odds", "how many", "sum", "total", 
        "cost", "math", "probability", "binary", "hex", "base", "cipher", 
        "decrypt", "reverse", "spell", "swaps", "alternating", "combinations",
        "permutations", "integer", "bit", "legs", "animals", "how much"
    ]
    is_code_task = any(trigger in task_lower for trigger in code_triggers)

    # Strategy 1: Python Code Generation
    if is_code_task:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this task precisely.\n"
            "2. For math/probability: Use exact arithmetic or exhaustive counting (itertools) if possible. For probabilities, output as 'numerator/denominator' or the exact float requested.\n"
            "3. For bitwise/hex: Handle signed integers and bit shifts correctly. Use hex() and format().\n"
            "4. For ciphers: Implement the shift/logic. Test common shifts if not specified.\n"
            "5. For counting: Define a dictionary of animals/legs and sum them up.\n"
            "6. For string tasks: Use Python string methods (e.g., [::-1] for reversal).\n"
            "7. IMPORTANT: The script MUST print ONLY the final answer as the last line. No other text.\n"
            "8. If the expected answer is a number, print the number. If a string, print the string.\n"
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
                # Clean up common artifacts like quotes or extra whitespace
                if ans:
                    ans = ans.strip('"').strip("'").strip()
                    # Check if it's a valid answer (not an error message)
                    if ans.lower() not in ["error", "none", "nan", "true", "false"]:
                        return ans
            
            # If code failed, update prompt with error details
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script to fix this. Return ONLY the code block."
            )

    # Strategy 2: Direct Reasoning (Fallback for pure semantic questions)
    # Use this if code-triggers weren't found or if code attempts failed.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanation, no preamble. "
        "If the question asks for a relationship, provide the word. "
        "If it asks for a number, provide the number. "
        "Just the answer."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Final Cleanup
    # If the model provides a sentence, try to isolate the answer.
    if len(fallback_ans.split()) > 10:
        fallback_ans = env.small(f"Extract only the core answer from this: '{fallback_ans}'", temperature=0.0)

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
        "- The agent failed to use Python for tasks like 'spell backward' or 'reverse list'.\n"
        "- The agent failed bitwise operations (returned decimal instead of hex).\n"
        "- The agent failed probability calculations (returned 0 or wrong values).\n"
        "- The agent failed semantic relationship tasks (returned names instead of roles).\n"
        "- The agent failed counting tasks (incorrect leg counts).\n"
        "- The agent failed Caesar cipher decryption.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Expand the 'code_triggers' list to be much more aggressive. Almost any task involving manipulation or calculation should use Python.\n"
        "2. Refine the Python prompt to be extremely explicit about formatting (hex, fractions, specific string formats).\n"
        "3. Improve the code extraction to be more robust.\n"
        "4. Add a secondary 'cleaning' step for the result if it's a number but looks like a float when it should be an int (e.g., 169.0 -> 169).\n"
        "5. Ensure the fallback 'direct reasoning' is extremely strict about returning ONLY the answer.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
