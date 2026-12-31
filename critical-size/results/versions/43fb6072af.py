
"""Version 3. Improved solve() with task classification and robust logic."""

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
    """Answer one task using a hybrid approach: Classification -> Execution or Reasoning."""
    
    # Step 1: Classify the task to decide the strategy.
    # We use the small model to decide if this is a "CODE" task (math, logic, counting, programming)
    # or a "TEXT" task (semantics, spelling, decryption, simple relationships).
    classification_prompt = (
        f"Classify this task into one of two categories: 'CODE' or 'TEXT'.\n"
        f"Task: {task}\n\n"
        "Use 'CODE' if it involves math, probability, counting, logic puzzles, or programming.\n"
        "Use 'TEXT' if it involves spelling, simple semantic relationships, decryption, or word manipulation.\n"
        "Respond with ONLY the word 'CODE' or 'TEXT'."
    )
    category = env.small(classification_prompt, temperature=0.0).strip().upper()

    if "CODE" in category:
        # Strategy A: Python-centric approach
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve the task.\n"
            "2. For probability, use exhaustive simulation or combinatorics (itertools).\n"
            "3. For counting, iterate through all possibilities.\n"
            "4. For binary/string logic, use bitwise or string manipulation.\n"
            "5. The script MUST print ONLY the final answer as the last line (e.g., print(result)).\n"
            "6. If the answer is a fraction, print it as 'numerator/denominator'.\n"
            "7. Return ONLY the python code inside a code block."
        )
        
        for attempt in range(3):
            code_reply = env.small(code_prompt, temperature=0.0)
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
                    return ans
            
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script to fix this. Return ONLY the code block."
            )
    
    # Strategy B: Direct reasoning (for TEXT tasks or if CODE fails)
    # We use a multi-step approach for reasoning to improve accuracy.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as a single word, a simple value, or a specific string. "
        "Do not include any explanations, justifications, or extra text. "
        "If it's a list, follow the format requested. If it's a relationship, provide only the word."
    )
    
    # If it was a CODE task and we reached here, it means the code attempts failed.
    # We try a more intensive reasoning prompt.
    if "CODE" in category:
        reasoning_prompt = (
            f"The coding approach failed. Solve this task through step-by-step reasoning, "
            f"but output ONLY the final answer.\nTask: {task}"
        )

    ans = env.small(reasoning_prompt, temperature=0.0).strip()
    
    # Cleanup: if the model is being chatty, try to extract the essence.
    if len(ans.split()) > 15:
        ans = env.small(f"Extract only the final answer from this text: '{ans}'", temperature=0.0).strip()
    
    # Final sanity check for common "chatty" prefixes
    for prefix in ["Answer: ", "The answer is ", "Result: "]:
        if ans.startswith(prefix):
            ans = ans[len(prefix):].strip()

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
        "1. Semantic tasks (relationships, spelling) were being handled by the code loop or failed due to bad extraction.\n"
        "2. Complex math (dice) requires better simulation/combinatorics in the code.\n"
        "3. Binary swap tasks need correct algorithmic logic.\n"
        "4. The 'CODE' vs 'TEXT' classification is key to avoiding running Python on semantic questions.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Refine the 'classification' step to be more accurate.\n"
        "- Ensure the 'TEXT' path is clean and doesn't include conversational filler.\n"
        "- Ensure the 'CODE' path uses itertools and robust math logic.\n"
        "- Improve the final answer cleaning logic.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
