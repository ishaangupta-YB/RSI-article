
"""Version 4. Improved solve() with robust task classification and specialized Python logic."""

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
    
    # Define categories for better decision making
    math_indicators = ["probability", "dice", "odds", "fraction", "percent", "math", "calculate", "how many", "total"]
    logic_indicators = ["if", "then", "relationship", "sisters", "brothers", "married", "family", "swaps", "alternating"]
    code_indicators = ["cipher", "decrypt", "caesar", "base", "convert", "binary", "hex", "reverse", "spell", "backward", "list"]
    
    # Decide if we should prioritize Python
    # We use Python for almost anything that isn't a simple semantic/identity question.
    use_python = any(ind in task_lower for ind in math_indicators + code_indicators + ["count", "how many"])
    
    # Strategy 1: Python Code Generation
    if use_python:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this task exactly.\n"
            "2. For math/probability: Use exact arithmetic or itertools. For fractions, use 'from fractions import Fraction'.\n"
            "3. For base conversion: Use int(val, base) and custom logic for target bases. Print the result.\n"
            "4. For ciphers: Implement the decryption logic (e.g., Caesar shift) and print the text.\n"
            "5. For string manipulation (reverse/spell): Use slicing or loops and print the result.\n"
            "6. For counting (legs/animals): Define a dictionary of animal leg counts and sum them.\n"
            "7. For family logic: Use variables to represent people and their relationships clearly.\n"
            "8. The script MUST print ONLY the final answer as the last line.\n"
            "9. If the answer is a fraction, print as 'numerator/denominator'.\n"
            "10. If the answer is a decimal (like 0.21875), print it as a float.\n"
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
                    return ans
            
            # If code failed, update prompt with error
            error_msg = result['stderr'] if result['stderr'] else result['stdout']
            code_prompt = (
                f"The previous Python code failed.\n"
                f"Task: {task}\n"
                f"Error/Output: {error_msg}\n"
                f"Please rewrite the Python script to fix this. Ensure the logic is robust. Return ONLY the code block."
            )

    # Strategy 2: Fallback to Direct Reasoning (for semantics or if Python fails)
    # This is used for "Who is X", "What is the relationship", etc.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as a single word, a simple value, or the exact requested string. "
        "Do not include any explanations, conversational filler, or extra text. "
        "Just the answer."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Post-process fallback answer
    fallback_ans = fallback_ans.strip().strip('"').strip("'")
    if len(fallback_ans.split()) > 10:
        # If the model is too wordy, try one more time to extract just the answer
        fallback_ans = env.small(f"Extract only the core answer from this text: '{fallback_ans}'. "
                                 "Do not include any other words.", temperature=0.0).strip()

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
        "- Reversal/Spelling: The model might have used a fallback instead of code.\n"
        "- Hex/Signed Ints: Math logic needs to handle signedness and bit-width explicitly.\n"
        "- Counting Legs: The model missed the Python approach for counting.\n"
        "- Caesar Cipher: The model didn't generate code to decrypt.\n"
        "- Probability: The model didn't use 'fractions' or 'itertools' correctly.\n"
        "- Family Logic: The model gave 'spouse' instead of 'wife'. Needs precise reasoning.\n"
        "- Base Conversion: Logic for target base < 10 or > 10 was incorrect.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Force Python for any task containing keywords like 'reverse', 'spell', 'cipher', 'base', 'probability', 'dice', 'how many', 'legs', 'swaps'.\n"
        "2. In the Python prompt, explicitly suggest using 'fractions.Fraction' for probability and 'itertools' for combinations/permutations.\n"
        "3. For bitwise math, remind the model to handle signed integers and specific bit-widths if mentioned.\n"
        "4. For Caesar ciphers, suggest iterating through all 26 possible shifts.\n"
        "5. For base conversion, suggest a loop-based approach for the target base.\n"
        "6. For string tasks (reverse/spell), ensure it uses Python slicing [::-1].\n"
        "7. Improve the fallback to be even more aggressive in stripping non-answer text.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
