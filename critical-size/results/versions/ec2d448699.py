
"""Version 4. Enhanced task classification, robust Python execution, and improved fallback reasoning."""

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
    """Answer one task using a multi-strategy approach: Python-first for logic/math, fallback for semantics."""
    
    # 1. Determine if this is a "Code-Heavy" task.
    # We use a broader set of triggers for Python.
    code_triggers = [
        "cipher", "decrypt", "caesar", "probability", "odds", "dice", "math", 
        "calculate", "how many legs", "count", "binary", "hex", "bit", "swaps",
        "reverse", "spell", "list", "integers", "fraction", "probability"
    ]
    is_code_task = any(trigger in task.lower() for trigger in code_triggers)

    # 2. Python Strategy
    if is_code_task:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this task.\n"
            "2. For math/probability: Use exact calculation (itertools, combinatorics) rather than simulation if possible. For dice, iterate through all possible outcomes.\n"
            "3. For Caesar Cipher: Determine the shift by trying all 26 possibilities and checking for readable text.\n"
            "4. For Binary/Hex/Bitwise: Use integer arithmetic and hex() or bin() functions. Handle signedness carefully if mentioned.\n"
            "5. For String manipulation (reverse/spell): Use Python slicing or list manipulation.\n"
            "6. For Counting (legs/people): Use a dictionary or a list of tuples to store counts and properties.\n"
            "7. For Swaps/Alternating: Implement the logic to check if a solution is even possible.\n"
            "8. IMPORTANT: The script MUST print ONLY the final answer as the last line. No extra text.\n"
            "9. If the answer is a fraction, print as 'n/d'. If it's a hex value, include '0x'.\n"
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
                    # Check if the answer is a valid number/string and not an error message
                    if ans.lower() not in ["error", "none", "nan", "null", ""]:
                        return ans
            
            # If code failed, refine the prompt with the error
            code_prompt = (
                f"The previous Python code failed or produced an incorrect output.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script to fix this. Ensure it handles the specific logic required. Return ONLY the code block."
            )

    # 3. Fallback Strategy (Direct Reasoning / Semantic)
    # Used if it's not a code task or if Python attempts failed.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as a single word, a simple value, or the exact requested string. "
        "Do not include any explanations, conversational filler, or extra text. "
        "If the task asks for a relationship, provide only the relationship word. "
        "If the task asks to reverse a list, provide the list in the requested format. "
        "Just the answer."
    )
    
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Post-processing for the fallback answer
    # If the model is too wordy, try one more tiny call to extract the core.
    if len(fallback_ans.split()) > 10:
        fallback_ans = env.small(f"Extract only the final answer from this text: '{fallback_ans}'. Output only the answer itself.", temperature=0.0)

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
        "- Caesar Cipher: The model failed to find the correct shift or provided gibberish.\n"
        "- Probability: The model returned a float instead of a fraction, or used simulation instead of exact math.\n"
        "- String/List: The model failed to reverse or format the output correctly.\n"
        "- Logic/Family: The model provided a sentence instead of a single word relationship.\n"
        "- Bitwise: The model failed to handle signed hex or large integer math.\n"
        "- Counting: The model missed certain animals or used wrong leg counts.\n"
        "- Binary Swaps: The model failed to identify impossible cases (-1).\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Refine the Python prompt to be even more explicit about 'Exact Math' vs 'Simulation'.\n"
        "2. Explicitly mention 'itertools' for combinations/permutations to ensure exactness.\n"
        "3. For Caesar Cipher, instruct the code to check all 26 shifts and look for the one that makes sense.\n"
        "4. For probability, insist on 'numerator/denominator' format.\n"
        "5. For semantic tasks, ensure the fallback prompt is extremely strict about 'single word' or 'exact string'.\n"
        "6. Add a cleaning step to the Python result to handle trailing punctuation.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
