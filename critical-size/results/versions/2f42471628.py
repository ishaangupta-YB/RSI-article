
"""Version 3. Improved solve() with task classification and robust execution.
The agent now attempts to classify the task to decide whether to use Python 
or direct reasoning, and uses a more sophisticated retry mechanism."""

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
    """Answer one task using a robust execution loop with classification."""
    
    # Step 0: Classification
    # Ask the small model to classify the task type to avoid using Python for semantics.
    class_prompt = (
        f"Classify this task into one of these categories: 'MATH_CODE', 'SEMANTIC', 'STRING_LOGIC'.\n"
        f"Task: {task}\n"
        f"Return only the category name."
    )
    classification = env.small(class_prompt, temperature=0.0).strip().upper()

    # Step 1: MATH_CODE path (Math, Probability, Counting, Base Conversion)
    if "MATH" in classification or "CODE" in classification:
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this task.\n"
            "2. Use 'itertools' if you need combinations or permutations.\n"
            "3. For probability, calculate the total successful outcomes and total possible outcomes, then print 'numerator/denominator'.\n"
            "4. For base conversion, ensure you handle the logic correctly.\n"
            "5. The script MUST print ONLY the final answer as the last line (e.g., print(result)).\n"
            "6. Do not include any other text or explanations in the output.\n"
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
                ans = result["stdout"].strip().split('\n')[-1].strip()
                if ans and ans.lower() not in ["error", "none", "nan", ""]:
                    return ans
            
            # Retry with error context
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script to fix this. Return ONLY the code block."
            )

    # Step 2: SEMANTIC or STRING_LOGIC path (Direct reasoning)
    # If the task is semantic (relationships, spelling, ciphers), we avoid code.
    # We also fallback to this if the MATH path fails.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as a single word, a simple value, or the requested string. "
        "Do not include any explanations, preamble, or extra text. "
        "If the task asks for a specific format (like a fraction or backward spelling), follow it strictly."
    )
    
    # Use the small model for reasoning
    ans = env.small(reasoning_prompt, temperature=0.0).strip()

    # Final cleanup: If the small model was too chatty, try to strip it.
    if len(ans.split()) > 15:
        ans = env.small(f"Extract only the final answer from this text: '{ans}'", temperature=0.0).strip()

    return ans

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
        + "\n\nANALYSIS:\n"
        "1. Semantic tasks (like relationships) were answered incorrectly because the agent likely tried to code them.\n"
        "2. Math tasks (like the jellyfish/animals one) failed due to incorrect arithmetic or logic in the generated code.\n"
        "3. String tasks (like spelling backward) were failed.\n"
        "4. Probability tasks (dice) require heavy computation (itertools) which the small model might struggle to write without guidance.\n"
        "5. Base conversion and bitwise tasks need precise logic.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- The classification step is key. Use a prompt to decide if the task is 'MATH_CODE' or 'SEMANTIC'.\n"
        "- For 'SEMANTIC' (relationships, spelling, ciphers), use direct small-model reasoning.\n"
        "- For 'MATH_CODE', provide much stricter instructions for the small model: emphasize 'itertools', probability fractions, and exact output format.\n"
        "- Ensure the code extraction is robust.\n"
        "- If the code output is a multi-line string, always take the last line.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
