
"""Version 3. Improved reasoning and task classification.
The agent now attempts to classify the task to choose the best strategy:
1. Direct reasoning for semantic/linguistic tasks.
2. Python code for math, logic, counting, and bitwise operations.
3. Robust error handling and fallback mechanisms."""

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
    """Answer one task using a hybrid strategy of classification and execution."""
    
    # Step 1: Classify the task to decide whether to use Python or direct reasoning.
    # This prevents semantic tasks from being fed into the code generator.
    classification_prompt = (
        f"Classify this task into one of two categories: 'PYTHON' or 'SEMANTIC'.\n"
        f"Task: {task}\n"
        f"Use 'PYTHON' if it involves math, counting, logic, bitwise ops, or simulations.\n"
        f"Use 'SEMANTIC' if it is a riddle, linguistic, relationship, or simple knowledge question.\n"
        f"Reply with only the word 'PYTHON' or 'SEMANTIC'."
    )
    category = env.small(classification_prompt, temperature=0.0).strip().upper()

    if "PYTHON" in category:
        # Step 2: Python-based approach
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this task.\n"
            "2. For probability, use brute-force simulation or exact combinatorics (itertools).\n"
            "3. For bitwise tasks, use hex/binary literals and handle signedness if implied.\n"
            "4. For counting, define a list or loop.\n"
            "5. The script MUST print ONLY the final answer as the last line.\n"
            "6. If the answer is a fraction, print it as 'numerator/denominator'.\n"
            "7. If the answer is a decimal, print it clearly.\n"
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
                if ans and ans.lower() not in ["error", "none", "nan", ""]:
                    # Quick cleanup of common code artifacts
                    if ans.startswith("Result: "): ans = ans[8:]
                    return ans.strip()
            
            # Error feedback for next attempt
            code_prompt = (
                f"The previous Python code failed.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script to fix this. Return ONLY the code block."
            )

    # Step 3: Semantic/Direct Reasoning approach (or fallback)
    # This is used if category is 'SEMANTIC' or if 'PYTHON' approach failed.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer. Be extremely concise. "
        "If it is a list, follow the requested format. "
        "If it is a word, provide only the word. "
        "Do not include explanations."
    )
    
    # We can try to use the small model directly. 
    # If the task is complex, we might try to ask for a 'thought' first, but 
    # with 3-call limit, we must be careful.
    ans = env.small(reasoning_prompt, temperature=0.0).strip()
    
    # Final cleanup for common errors (like extra quotes or punctuation)
    if len(ans.split()) > 15:
        ans = env.small(f"Extract only the final answer from this text: '{ans}'", temperature=0.0).strip()
    
    # Remove common wrapping like "The answer is: " or quotes
    for prefix in ["The answer is ", "Answer: ", "Result: "]:
        if ans.startswith(prefix):
            ans = ans[len(prefix):]
    ans = ans.strip("'\" .")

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
        "1. Semantic tasks (relationships, ciphers) were likely misclassified or the fallback was too messy.\n"
        "2. Math tasks (probability, counting) require more robust code (e.g., itertools, exact math).\n"
        "3. Bitwise tasks require specific handling of hex/signedness.\n"
        "4. Formatting issues (lists, decimals) need careful extraction.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Use a classification step to separate 'PYTHON' and 'SEMANTIC' tasks.\n"
        "- For 'PYTHON', provide much more detailed instructions to the small model (use itertools, handle large numbers, etc.).\n"
        "- For 'SEMANTIC', provide a very strict prompt to minimize extra words.\n"
        "- Ensure the extraction of the final answer is clean.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
