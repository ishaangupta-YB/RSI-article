
"""Version 3. Improved solve() with task classification and robust reasoning."""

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
    """Answer one task using a classification-based approach."""
    
    # Step 1: Classify the task to decide the primary strategy
    # We use a very cheap call to determine if this is a 'coding' task or 'semantic/text' task.
    classification_prompt = (
        f"Classify this task into one of two categories: 'CODE' or 'TEXT'.\n"
        f"Use 'CODE' if the task involves math, counting, logic puzzles, or data processing.\n"
        f"Use 'TEXT' if the task involves spelling, word manipulation, semantic relationships, or decryption.\n\n"
        f"Task: {task}\n"
        f"Category:"
    )
    category_reply = env.small(classification_prompt, temperature=0.0).strip().upper()
    is_code_task = "CODE" in category_reply

    if is_code_task:
        # Strategy A: Python Code Generation
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve the task.\n"
            "2. For probability, use exhaustive simulation or combinatorial math (itertools).\n"
            "3. For binary/string manipulation, implement the logic explicitly.\n"
            "4. The script MUST print ONLY the final answer as the last line (e.g., print(result)).\n"
            "5. If the answer is a fraction, print it as 'numerator/denominator'.\n"
            "6. If the answer is a single word, print just that word.\n"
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
                    # Check if it looks like a long explanation instead of an answer
                    if len(ans.split()) < 20:
                        return ans
            
            # Update prompt for retry
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script to fix this. Use itertools if needed. Return ONLY the code block."
            )

    # Strategy B: Direct Reasoning (for TEXT tasks or if CODE fails)
    # We use a more aggressive instruction set for the small model to get a clean answer.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. Solve the task carefully.\n"
        "2. Provide ONLY the final answer.\n"
        "3. No explanations, no preamble, no 'The answer is...', no extra text.\n"
        "4. If it's a word, just the word. If it's a number, just the number."
    )
    
    # We try the small model first.
    ans = env.small(reasoning_prompt, temperature=0.0).strip()
    
    # If the small model returns a long sentence, try to clean it up.
    if len(ans.split()) > 15:
        clean_prompt = f"Extract only the core answer (a single word or number) from this text: '{ans}'"
        ans = env.small(clean_prompt, temperature=0.0).strip()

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
        "1. Classification: We added a classification step to separate 'CODE' and 'TEXT' tasks.\n"
        "2. Semantic failures: The 'TEXT' category uses direct reasoning with strict output constraints.\n"
        "3. Math/Logic failures: The 'CODE' category uses more robust instructions (itertools, simulation).\n"
        "4. Cleaning: We added a cleaning step if the small model provides long-winded answers.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Refine the classification logic.\n"
        "- Improve the 'CODE' prompt to explicitly mention 'itertools' and 'probability simulation'.\n"
        "- Ensure the 'TEXT' fallback is extremely strict about outputting ONLY the answer.\n"
        "- Handle the case where the small model's code output is actually a sentence.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
